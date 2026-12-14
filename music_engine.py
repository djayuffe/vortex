"""Repair note attacks while preserving the original 16-row tempo and score layout."""

import hashlib


def corrected_driver(source, target):
    """Apply the hard restart used by the main demo to the stereo album player."""
    code = source.read_text()
    start = 'sp_hr:  lda sp_hrf,x'
    end = '++      rts'
    before, jump, routine = code.partition(start)
    _, stop, after = routine.partition(end)
    if not jump or not stop:
        raise ValueError('Could not find the album hard-restart routine')
    # LDY/LDX addressing keeps the old routine length and table addresses.
    code = before + '''sp_hr:  lda sp_hrf,x
        beq ++
        lda #0
        sta sp_hrf,x
        stx sp_sv
        ldy sp_bk,x
        ldx sp_vr,y
        sta SID_BASE + $05,x
        sta SID_BASE + $06,x
        ldx sp_gate,y
        beq +
        sta sp_gate,y
        ldx sp_vr,y
        lda sp_wf,y
        sta SID_BASE + $04,x
+       ldx sp_sv
++      rts''' + after
    old_attack = '''.att:   ldy sp_pi1,x                    ; hard restart before it?
        lda T_IFG,y
        and #1
        sta sp_hrf,x'''
    new_attack = '''.att:   ldy sp_pi1,x                    ; instrument stays in Y for voice setup
        lda #1                           ; every fresh attack, never legato
        !fill 3, $ea                     ; retain the original table addresses
        sta sp_hrf,x'''
    if code.count(old_attack) != 1:
        raise ValueError('Could not find the album note preparation')
    code = code.replace(old_attack, new_attack)
    # Read the first waiting event on the row tick. The other two voices
    # then finish fetching before the two-tick restart window, even at 188 BPM.
    row_tail = '+       jmp .voices\n.mid:'
    if code.count(row_tail) != 1:
        raise ValueError('Could not find the album row scheduler')
    target.write_text(code.replace(row_tail, '+       jmp .mid\n.mid:'), encoding='ascii')


def trace_score(player, tunes, bar_ticks, bars, *, repair=True):
    """Hash every tick and audit all fresh attacks on both SID models."""
    class AuditedPlayer(player):
        def __init__(self, tune):
            self.attacks = self.lost = self.unprepared = self.legato = self.short = 0
            self.zero_ticks = [2, 2, 2]
            self.fetch_on_row = False
            super().__init__(tune)

        def fetch(self, voice):
            super().fetch(voice)
            if repair and self.pn1[voice] < 0x60 and self.pl1[voice] == 0:
                self.hrf[voice] = 1

        def play(self, voice):
            if self.pn1[voice] < 0x60:
                if self.pl1[voice]:
                    self.legato += 1
                else:
                    base = voice * 7
                    self.attacks += 1
                    self.lost += bool(self.sh[base + 4] & 1)
                    self.unprepared += bool(self.sh[base + 5] or self.sh[base + 6])
                    self.short += self.zero_ticks[voice] < 2
            super().play(voice)

        def voice(self, slot):
            if self.fetch_on_row:
                self.fetch_on_row = False
                for voice in (2, 1, 0):
                    if self.fpd[voice]:
                        self.fpd[voice] = 0
                        self.fetch(voice)
                        break
            super().voice(slot)

        def tick(self):
            mid_row = self.rt > 1
            self.fetch_on_row = repair and not mid_row
            registers = super().tick()
            if repair and mid_row and self.rt <= 2:
                for voice in range(3):
                    if self.cnt[voice] == 1 and self.hrf[voice]:
                        self.hrf[voice] = 0
                        base = voice * 7
                        registers[base + 5:base + 7] = [0, 0]
                        self.sh[base + 5:base + 7] = [0, 0]
            for voice in range(3):
                base = voice * 7
                ready = not any(registers[base + 5:base + 7]) and not registers[base + 4] & 1
                self.zero_ticks[voice] = self.zero_ticks[voice] + 1 if ready else 0
            return registers

    channels = [AuditedPlayer(tune) for tune in tunes]
    digest = hashlib.sha256()
    opening = 4 * bar_ticks
    total = (bars + 4) * bar_ticks
    for tick in range(1, total + 1):
        for channel in channels:
            digest.update(bytes(channel.tick()))
        if tick == opening:
            opening_hash = digest.hexdigest()
    audit = {field: sum(getattr(chip, field) for chip in channels)
             for field in ('attacks', 'lost', 'unprepared', 'legato', 'short')}
    if repair:
        assert audit['lost'] == audit['unprepared'] == audit['short'] == 0, (tunes[0].name, audit)
    return {'frames': opening, 'sha256': opening_hash,
            'loop': {'frames': total, 'sha256': digest.hexdigest()}, 'attacks': audit}
