; OUT OF THIS WORLD / 6510 music demo
; SID banks $1100/$3000, VIC screen $4800, font $5000, staging $6000,
; relocated program $7100-$aeff. Standalone disk; with -DTRACKMO=1
; -DTM_TRACK=n one track as a load unit for the c64-effects-2 full demo
; (build.py --trackmo), program at $6400.
SCREEN = $4800
SCREEN_ALT = $4c00
COLOR = $d800
COLOR_DELTA = (COLOR-SCREEN)/256
FONT = $5000
STAGE = $6000
COLOR_BACK = STAGE ; KERNAL load buffer, reused only after the load completes
!ifdef TRACKMO {
APP = $6400                             ; no staging: the track is in place
} else {
APP = $7100
}
LEFT = $1100
ROW_TIMER = bank0_sp_rt
KICK_TAIL = 8
FULL_VOLUME = 4
PUBLISH_LINE = 250 ; after the final PAL badline, well ahead of the next one
RIGHT = $3000
SRC = $fb
DST = $fd
!ifdef TRACKMO {
; The full demo of c64-effects-2 starts the unit at $0801 with $01 = $35. No
; KERNAL, no BASIC; the RAM under the I/O ($d000-$dfff) holds the demo's kit
; and $0100-$01df its stub, neither is touched.
PORT_IO   = $35                         ; I/O, all ROM off
PORT_FONT = $31                         ; the character ROM, for the font copy
} else {
PORT_IO   = $36                         ; I/O and the KERNAL (loader, GETIN, IRQ)
PORT_FONT = $33
}
!source "music/state.inc"

!macro ptr .target, .addr {
    lda #<.addr
    sta .target
    lda #>.addr
    sta .target+1
}
!macro move .from, .to, .size {
    +ptr SRC, .from
    +ptr DST, .to
    ldx #>.size
    lda #<.size
    jsr copy
}

!ifdef TRACKMO {
* = $0801
    jmp app_start                       ; the full demo enters here; the image is in place
* = APP
} else {
* = $0801
    !byte $0b,$08,$0a,$00,$9e,$32,$30,$36,$31,$00,$00,$00
    sei
    lda #$36
    sta $01
    +ptr SRC, image
    +ptr DST, APP
    ldx #>(app_end-app_start)
    ldy #0
relocate:
    lda (SRC),y
    sta (DST),y
    iny
    bne relocate
    inc SRC+1
    inc DST+1
    dex
    bne relocate
    jmp APP
}

image:
!pseudopc APP {
app_start:
!ifdef TRACKMO {
    sei
    ldx #$ff
    txs
    lda #PORT_IO
    sta $01
    lda #$7f                           ; the kit's interrupt sources off
    sta $dc0d
    sta $dd0d
    lda $dc0d
    lda $dd0d
    lda #0
    sta $d01a
    lda #$ff
    sta $d019
}
    lda $ba
    cmp #8
    bcc default_drive
    cmp #12
    bcc save_drive
default_drive:
    lda #8
save_drive:
    sta drive
    lda #1
    sta $cc
    lda #0
    sta $c6
    sta $d015
    sta $d020
    sta $d021
    sta $d01a
    lda #$ff
    sta current
    ; VIC bank $4000. Keep the IEC lines untouched.
    lda $dd02
    ora #3
    sta $dd02
    lda $dd00
    and #$fc
    ora #2
    sta $dd00
    lda #$24
    sta $d018
    lda #$08
    sta $d016
    lda #PORT_FONT
    sta $01
    +move $d000, FONT, $0800
    lda #PORT_IO
    sta $01
    +move glyph_art, FONT + 96 * 8, glyph_end - glyph_art
    +move logo_art, FONT + 192 * 8, logo_end - logo_art
    +move mesh_lo, FONT + 118 * 8, mesh_lo_end - mesh_lo
    +move mesh_hi, FONT + 236 * 8, mesh_hi_end - mesh_hi
    +move sprite_art, SPRITE_START, sprite_end - sprite_art
    ldx #5
-   lda spark_ptrs,x
    sta SCREEN+$3f8,x
    sta SCREEN_ALT+$3f8,x
    dex
    bpl -
    lda #$3f
    sta $d01b                          ; particles sit behind scene pixels
    lda #0
    sta $d017
    sta $d01c
    sta $d01d
    lda #<bank_nmi
    sta $fffa
    lda #>bank_nmi
    sta $fffb
    jsr sid2_detect
!ifdef TRACKMO {
    lda #1
    sta gfx_ready                      ; the atlas came with the unit
    sta autoplay                       ; the end of the track ends the chapter
    lda #TM_TRACK
    sta selected
    jsr song_ready
    lda #$1b
    sta $d011
    +ptr $fffe, raster_irq
} else {
    jsr paint_menu
    lda #$1b
    sta $d011
    +ptr $0314, raster_irq
}
    lda #PUBLISH_LINE
    sta $d012
    lda #1
    sta $d019
    sta $d01a
    cli
!ifndef TRACKMO {
    jsr load_graphics
}
main:
    jsr wait_frame
    lda autoplay_due
    beq frame_ready
!ifdef TRACKMO {
    jmp tm_exit                        ; the track is over: back to the kit
} else {
    lda #0
    sta autoplay_due
    jsr next_track
    jmp main
}
frame_ready:
    lda flip_pending
    sta published
    beq poll_keys
    jsr publish_frame
poll_keys:
!ifdef TRACKMO {
    jsr tm_keys
} else {
    jsr $ffe4
    beq maybe_draw
    jsr keys
}
maybe_draw:
    lda view
    beq main
    lda paused
    beq render_next
    lda redraw
    beq main
render_next:
    lda wipe_clone
    beq dispatch_frame
    lda published
    bne main                         ; clone and color commit each need their own frame
    lda #0
    sta wipe_clone
    sta render_stage
    jsr clone_front
    jmp main
dispatch_frame:
    lda render_stage
    beq frame_prepare
    cmp #1
    beq frame_clear
    jsr art
    lda #0
    sta render_stage
    sta redraw
    jmp main
frame_prepare:
    jsr prepare_art
    lda #1
    sta render_stage
    jmp main
frame_clear:
    jsr clear_art
    lda #2
    sta render_stage
    jmp main

; The visible character page and the single hardware color RAM commit
; together. Page-ordered copying stays ahead of every VIC-II badline.
!macro publish_colors .offset {
    ldx #0
-   !for cell,0,15 {
        lda COLOR_BACK+.offset+cell,x
        sta COLOR+.offset+cell,x
    }
    txa
    clc
    adc #16
    tax
    bne -
}

publish_frame:
    lda #0
    sta flip_pending
    lda back_page
    beq show_primary
    lda #$34
    bne show_canvas
show_primary:
    lda #$24
show_canvas:
    sta $d018
    lda back_page
    eor #4
    sta back_page
    +publish_colors $000
    +publish_colors $100
    +publish_colors $200
    +publish_colors $300
    rts

bank_nmi:
    rti

; The atlas loads once at boot. It is kept in spare RAM, including the
; space under the KERNAL and I/O. The music loader never touches it.
load_graphics:
    ldx #gfx_loading_end-gfx_loading-1
-   lda gfx_loading,x
    sta SCREEN+21*40+2,x
    lda #7
    sta COLOR+21*40+2,x
    dex
    bpl -
    lda #0
    sta gfx_index
    sta gfx_name_offset
    sta gfx_fault
load_graphics_piece:
    lda gfx_name_offset
    clc
    adc #<gfx_names
    tax
    lda #>gfx_names
    adc #0
    tay
    jsr load_file
    bcs graphics_error
    +ptr SRC, STAGE
    php
    sei
    lda #$34
    sta $01
    jsr read_chunk
    lda #PORT_IO
    sta $01
    plp
    lda gfx_name_offset
    clc
    adc #3
    sta gfx_name_offset
    inc gfx_index
    lda gfx_index
    cmp #NUM_GFX_FILES
    bcc load_graphics_piece
    lda #1
    sta gfx_ready
    jmp paint_menu
graphics_error:
    lda #1
    sta gfx_fault
    ldx #gfx_error_end-gfx_error-1
-   lda gfx_error,x
    sta SCREEN+21*40+2,x
    lda #10
    sta COLOR+21*40+2,x
    dex
    bpl -
    rts

; SID playback is clocked by the VIC, independently of menu redraws.
; The KERNAL entry saves A/X/Y before reaching this vector (in the full
; demo the hardware vector points here and the handler saves them).
raster_irq:
!ifdef TRACKMO {
    pha
    txa
    pha
    tya
    pha
}
    lda $d019
    and #1
    beq kernal_irq
    sta $d019
    lda current
    bmi raster_done
    jsr play_audio
    lda view
    beq raster_done
    jsr animate_sparks
    lda #$3f
    sta $d015
raster_done:
    inc frame_clock
!ifdef TRACKMO {
kernal_irq:                          ; (no other source is on)
    pla
    tay
    pla
    tax
    pla
    rti
} else {
    jmp $ea81                        ; KERNAL register restore and RTI
kernal_irq:
    jmp $ea31                        ; CIA timer and keyboard scan
}

; Six VIC-II sprites trace the musical position around a two-bar orbit.
; Left and right SID activity light the two sets of particles.
animate_sparks:
    lda last_row
    and #15
    asl
    ldx row_age
    cpx row_half
    bcc +
    ora #1
+   ldx bar
    pha
    txa
    and #1
    beq +
    pla
    ora #32
    bne spark_time
+   pla
spark_time:
    sta spark_phase
    lda #0
    sta spark_msb
    ldx #5
spark_loop:
    lda spark_phase
    clc
    adc spark_offsets,x
    and #63
    tay
    lda spark_x_hi,y
    beq +
    lda spark_msb
    ora spark_bit,x
    sta spark_msb
+   lda spark_x,y
    pha
    lda spark_y,y
    pha
    txa
    asl
    tay
    pla
    sta $d001,y
    pla
    sta $d000,y
    cpx #3
    bcc spark_left
    lda mono                         ; (one SID: all six follow SID 1)
    bne spark_left
    lda bank1_sp_pp
    bcs spark_ink
spark_left:
    lda bank0_sp_pp
spark_ink:
    cmp #3
    bcs +
    lda spark_flash,x
    bcc spark_color
+   lda spark_base,x
spark_color:
    sta $d027,x
    dex
    bpl spark_loop
    lda spark_msb
    sta $d010
    rts

spark_ptrs:
    !byte (SPRITE_START-$4000)/64, (SPRITE_START-$4000)/64, (SPRITE_START-$4000)/64
    !byte (SPRITE_START-$4000)/64+1, (SPRITE_START-$4000)/64+1, (SPRITE_START-$4000)/64+1
spark_offsets: !byte 0, 10, 21, 32, 42, 53
spark_bit:     !byte 1, 2, 4, 8, 16, 32
spark_flash:   !byte 3, 14, 3, 7, 13, 7
spark_base:    !byte 11, 6, 11, 11, 5, 11
spark_phase:   !byte 0
spark_msb:     !byte 0

wait_frame:
    lda frame_clock
-   cmp frame_clock
    beq -
    rts

; Copy X full pages and A tail bytes. SRC and DST may be unaligned.
copy:
    sta copy_tail+1
    ldy #0
    cpx #0
    beq copy_tail
copy_pages:
    lda (SRC),y
    sta (DST),y
    iny
    bne copy_pages
    inc SRC+1
    inc DST+1
    dex
    bne copy_pages
copy_tail:
    ldx #0
    beq copy_done
copy_short:
    lda (SRC),y
    sta (DST),y
    iny
    dex
    bne copy_short
copy_done:
    rts

keys:
    ldx view
    bne playback_keys
    cmp #$11
    beq menu_down
    cmp #$91
    beq menu_up
    cmp #$0d
    beq launch_jump
    cmp #'R'
    bne +
    lda gfx_fault
    beq keys_done
    jmp load_graphics
+   cmp #'A'
    bcc keys_done
    cmp #'O'
    bcs keys_done
    sec
    sbc #'A'
    sta selected
launch_jump:
    jmp launch
menu_down:
    jsr unhighlight
    inc selected
    lda selected
    cmp #14
    bcc menu_new
    lda #0
    sta selected
    beq menu_new
menu_up:
    jsr unhighlight
    dec selected
    bpl menu_new
    lda #13
    sta selected
menu_new:
    jmp highlight
keys_done:
    rts

playback_keys:
    cmp #'M'
    bne +
    lda current
    sta selected
    jmp paint_menu
+   cmp #'V'
    bne +
    jmp queue_scene
+   cmp #'H'
    bne key_autoplay
    lda overlay
    eor #1
    sta overlay
    lda paused
    beq +
    lda #0
    sta wipe_active
    sta wipe_clone
    sta render_stage
+   jmp redraw_if_paused
key_autoplay:
    cmp #'T'
    bne +
    lda autoplay
    eor #1
    sta autoplay
    jmp redraw_if_paused
+   cmp #$20
    bne +
    jmp pause_toggle
+   cmp #$1d
    beq next_track
    cmp #$3e
    beq next_track
    cmp #$9d
    beq previous_track
    cmp #$3c
    beq previous_track
    cmp #'1'
    bcc keys_done
    cmp #'1'+NUM_SCENES
    bcs keys_done
    sec
    sbc #'1'
    sta requested_scene
    rts
previous_track:
    lda current
    bne +
    lda #14
+   sec
    sbc #1
    sta selected
    jmp launch
next_track:
    lda current
    clc
    adc #1
    cmp #14
    bcc +
    lda #0
+   sta selected
    jmp launch

launch:
    lda selected
    cmp current
    bne new_song
    jmp paint_player
new_song:
    lda current
    sta previous_song
    ldx #$ff
    stx current                       ; IRQ must ignore the banks while they load
    jsr mute
    jsr paint_menu
    ldx #loading_end-loading-1
-   lda loading,x
    sta SCREEN+21*40+2,x
    lda #7
    sta COLOR+21*40+2,x
    dex
    bpl -
    ldx selected
    lda track_tens,x
    sta filename+1
    lda track_ones,x
    sta filename+2
    ldx #<filename
    ldy #>filename
    jsr load_file
    bcc unpack_track
    lda previous_song
    sta current
    ldx #load_error_end-load_error-1
-   lda load_error,x
    sta SCREEN+21*40+2,x
    lda #10
    sta COLOR+21*40+2,x
    dex
    bpl -
    rts
load_file:
    lda #3
    jsr $ffbd                             ; SETNAM
    lda #2
    ldx drive
    ldy #1
    jsr $ffba                             ; SETLFS
    lda #0
    ldx #<STAGE
    ldy #>STAGE
    jmp $ffd5                             ; LOAD

unpack_track:
    +move bank_a, LEFT, bank_a_end-bank_a
    +move bank_b, RIGHT, bank_b_end-bank_b
    +ptr SRC, STAGE
    jsr read_chunk
    jsr read_chunk
apply_patch:
    jsr getbyte
    sta DST
    jsr getbyte
    cmp #0
    beq song_ready
    sta DST+1
    jsr getbyte
    sta (DST),y
    jmp apply_patch
song_ready:
    lda #0
    sta paused
    sta bar
    sta scene_age
    sta kick
    sta render_stage
    sta row_age
    lda #FULL_VOLUME
    sta audio_level
    lda #$ff
    sta last_row
    sta requested_scene
    ldx selected
    lda initial_scene,x
    sta scene
    jsr LEFT
    jsr right_init
    lda #2
    sta audio_warmup
    lda selected
    sta current
    jmp paint_player

getbyte:
    ldy #0
    lda (SRC),y
    inc SRC
    bne +
    inc SRC+1
+   rts

; Read a <destination,length> segment and skip its data.
read_chunk:
    jsr getbyte
    sta DST
    jsr getbyte
    sta DST+1
    jsr getbyte
    sta chunk_len
    jsr getbyte
    sta chunk_len+1
    tax
    lda SRC
    clc
    adc chunk_len
    sta chunk_next
    lda SRC+1
    adc chunk_len+1
    sta chunk_next+1
    lda chunk_len
    jsr copy
    lda chunk_next
    sta SRC
    lda chunk_next+1
    sta SRC+1
    rts

mute:
    lda #0
    sta $d020
    sta audio_level
    ldx previous_song
    bmi +
    lda bank0_sp_fm
    sta $d418
    lda mono
    bne +
    lda bank1_sp_fm
    sta $d438
+   rts

pause_toggle:
    lda paused
    eor #1
    sta paused

redraw_if_paused:
    lda #1
    sta redraw
    rts

; Freeze the sequencers immediately on pause. Ramp the DACs while retaining
; their filter modes. Resume with the player's native per-chip volume fade.
play_audio:
    lda audio_warmup
    beq +
    dec audio_warmup
    rts
+   lda paused
    beq audio_resume
    ldx audio_level
    beq audio_idle
    dex
    stx audio_level
    lda bank0_sp_vol
    cmp volume_cap,x
    bcc +
    lda volume_cap,x
+   ora bank0_sp_fm
    sta $d418
    lda mono
    bne audio_idle
    lda bank1_sp_vol
    cmp volume_cap,x
    bcc +
    lda volume_cap,x
+   ora bank1_sp_fm
    sta $d438
audio_idle:
    rts

audio_resume:
    ldx audio_level
    cpx #FULL_VOLUME
    beq audio_tick
    inx
    stx audio_level
    lda volume_fade,x
    sta bank0_sp_fade
    sta bank1_sp_fade
    inc bank0_sp_vdf
    inc bank1_sp_vdf
audio_tick:
    jsr LEFT+3
    jsr right_play
    jmp observe

volume_cap:  !byte 0, 4, 8, 12, 15
volume_fade: !byte 15, 11, 7, 3, 0

observe:
    lda bank0_sp_pp
    beq accent
    lda mono                            ; (one SID: bank 1 does not run)
    bne +
    lda bank1_sp_pp
    beq accent
+
    lda kick
    beq read_row
    dec kick
    jmp read_row
accent:
    lda #KICK_TAIL
    sta kick
read_row:
    lda view
    beq +
    ldx kick
    lda border_pulse,x
    sta $d020
+   lda bank0_sp_rp
    cmp last_row
    bne changed_row
    inc row_age
    rts
changed_row:
    ldx last_row
    sta last_row
    lda #0
    sta row_age
    lda ROW_TIMER
    lsr
    sta row_half
    lda last_row
    bne observe_done
    lda #0
    sta wipe_active
    sta wipe_clone
    cpx #$ff
    beq activate_scene
    inc bar
    ldx current
    lda bar
    cmp bar_count,x
    bcc scene_sync
    lda #0
    sta bar
    lda autoplay
    beq scene_sync
    sta autoplay_due
    rts
scene_sync:
    inc scene_age
    lda scene_age
    cmp #8
    bcc activate_scene
    lda requested_scene
    bpl activate_scene
    jsr queue_scene
activate_scene:
    ldx requested_scene
    bmi observe_done
    lda #$ff
    sta requested_scene
    cpx scene
    beq observe_done
    stx scene
    lda #0
    sta scene_age
    sta render_stage
    lda view
    beq observe_done
    lda #1
    sta wipe_active
    sta wipe_clone
observe_done:
    rts

queue_scene:
    ldx requested_scene
    bpl +
    ldx scene
+   inx
    cpx #NUM_SCENES
    bcc +
    ldx #0
+   stx requested_scene
    rts

paint_menu:
    lda #0
    sta view
    sta flip_pending
    sta wipe_active
    sta wipe_clone
    sta $d020
    sta $d015
    lda #$24
    sta $d018
    +move screen_menu, SCREEN, 1000
    +move color_menu, COLOR, 1000
    ldx current
    bmi +
    lda menu_row_lo,x
    sta DST
    lda menu_row_hi,x
    sta DST+1
    ldy #1
    lda #115
    sta (DST),y
    lda DST+1
    clc
    adc #COLOR_DELTA
    sta DST+1
    lda #13
    sta (DST),y
+   jsr highlight
    lda gfx_fault
    beq +
    jmp graphics_error
+   rts
highlight:
    lda #115
    ldy #1
    bne mark_selection
unhighlight:
    lda #32
    ldy #15
mark_selection:
    sty menu_ink
    pha
    ldx selected
    lda menu_row_lo,x
    sta DST
    lda menu_row_hi,x
    sta DST+1
    pla
    ldy #2
    sta (DST),y
    lda DST+1
    clc
    adc #COLOR_DELTA
    sta DST+1
    lda #7
    sta (DST),y
    lda menu_ink
    ldy #30
-   sta (DST),y
    dey
    cpy #7
    bne -
    rts

paint_player:
    lda gfx_ready
    bne +
    jmp paint_menu
+   lda #1
    sta view
    lda #0
    sta flip_pending
    sta render_stage
    sta visible_overlay
    sta wipe_active
    sta wipe_clone
    lda #$24
    sta $d018
    jsr clear_primary
    jsr clear_secondary
    lda #4
    sta back_page
    jmp redraw_if_paused

; Freeze a clean copy of the outgoing picture in both buffers. Subsequent
; frames replace only the revealed area, so the C64 still flips complete frames.
!macro clone_screen .from,.to {
    ldx #0
-   !for page,0,3 {
        lda .from+page*256,x
        sta .to+page*256,x
    }
    inx
    bne -
}
clone_front:
    lda back_page
    beq clone_secondary
    +clone_screen SCREEN, SCREEN_ALT
    rts
clone_secondary:
    +clone_screen SCREEN_ALT, SCREEN
    rts

prepare_art:
    lda #0
    sta cached_wipe
    lda wipe_active
    beq phase_from_beat
    lda last_row
    asl
    asl
    clc
    adc #2
    ldx row_age
    cpx row_half
    bcc set_clip
    adc #1                             ; carry set: advance two ranks
set_clip:
    sta cached_wipe
phase_from_beat:
    lda last_row
    and #7
    asl
    ldx row_age
    cpx row_half
    bcc +
    ora #1
+   tay
    ldx scene
    stx cached_scene
    lda beat_phase,y
    clc
    adc scene_start,x
    tay
    lda art_lo,y
    sta cached_art
    lda art_hi,y
    sta cached_art+1
    rts

!macro clear_canvas .page {
    ldx #125
    lda #32
-   dex
    !for block,0,7 {
        sta .page+block*125,x
    }
    bne -
}
clear_primary:
    +clear_canvas SCREEN
    rts
clear_secondary:
    +clear_canvas SCREEN_ALT
    rts

clear_art:
    lda back_page
    clc
    adc #>SCREEN
    sta draw_bank
    lda cached_wipe
    bne clear_wipe
    lda back_page
    beq clear_primary
    jmp clear_secondary

; x+y gives a diagonal frontier. Only the incoming side gets erased
; or redrawn. A bright two-pixel tile marks the advancing edge.
clear_wipe:
    ldx #0
wipe_row:
    lda cached_wipe
    stx wipe_row_index
    sec
    sbc wipe_row_index
    bcc wipe_clear_done
    tay
    lda wipe_rows_lo,x
    sta DST
    lda wipe_rows_hi,x
    clc
    adc draw_bank
    sta DST+1
    cpy #40
    bcc wipe_beam
    ldy #40
    bne wipe_erase
wipe_beam:
    lda #117
    sta (DST),y
    cpy #0
    beq wipe_next
wipe_erase:
    dey
    lda #32
-   sta (DST),y
    dey
    bpl -
wipe_next:
    inx
    cpx #25
    bne wipe_row
wipe_clear_done:
    rts

; Each block shares one screen page and depth shade. Full frames use the
; straight plot loop. During a wipe, the rank table clips each plot to
; the revealed side of the edge.
art:
    lda #<point_ink
    ldx #>point_ink
    ldy cached_wipe
    beq +
    lda #<point_gate
    ldx #>point_gate
+   sta point_branch+1
    stx point_branch+2
    lda cached_wipe
    beq +
    jsr color_beam
+   ldy cached_scene
    lda palette_offsets,y
    ldx kick
    cpx #3
    bcc +
    adc #7
    cpx #6
    bcc +
    adc #7
+   sta shade_base
    lda cached_art
    sta SRC
    lda cached_art+1
    sta SRC+1
    ; In RAM mode, the renderer can read the atlas under ROM and I/O.
    ; It writes the back color plane in RAM, so no I/O writes are needed.
    php
    sei
    lda #$34
    sta $01
art_group:
    jsr getbyte
    cmp #255
    bne +
    jmp art_complete
+   pha
    and #3
    clc
    adc draw_bank
    sta art_char+2
    pla
    pha
    and #3
    clc
    adc #>wipe_ranks
    sta rank_cell+2
    pla
    pha
    and #3
    clc
    adc #>COLOR_BACK
    sta art_color+2
    pla
    lsr
    lsr
    ora shade_base
    tay
    lda palette,y
    sta art_ink+1
    jsr getbyte
    sta art_end+1
    sta art_count
    lda SRC
    sta art_position+1
    lda SRC+1
    sta art_position+2
    lda SRC
    clc
    adc art_count
    sta art_glyph+1
    lda SRC+1
    adc #0
    sta art_glyph+2
    lda art_glyph+1
    clc
    adc art_count
    sta SRC
    lda art_glyph+2
    adc #0
    sta SRC+1
    ldy #0
art_points:
art_position:
    lda $ffff,y
    tax
point_branch:
    jmp point_ink
point_gate:
rank_cell:
    lda wipe_ranks,x
    cmp cached_wipe
    bcs point_skip
point_ink:
art_glyph:
    lda $ffff,y
art_char:
    sta SCREEN,x
art_ink:
    lda #0
art_color:
    sta COLOR_BACK,x
point_skip:
    iny
art_end:
    cpy #0
    bne art_points
    jmp art_group
art_complete:
    lda #PORT_IO
    sta $01
    plp
    lda cached_wipe
    beq art_hud_state
    lda visible_overlay
    jmp art_hud
art_hud_state:
    lda overlay
    sta visible_overlay
art_hud:
    beq +
    jsr draw_hud
+   lda #1
    sta flip_pending
    rts

; Stage the beam color only when the frame is ready to be plotted.
; An interrupted clear must leave the outgoing colors intact.
color_beam:
    ldx kick
    lda #3
    cpx #2
    bcc +
    lda #7
+   sta beam_ink+1
    ldy cached_wipe
    ldx #0
beam_row:
    cpy #40
    bcs beam_next
    lda wipe_rows_lo,x
    sta SRC
    lda wipe_rows_hi,x
    clc
    adc #>COLOR_BACK
    sta SRC+1
beam_ink:
    lda #3
    sta (SRC),y
beam_next:
    dey
    bmi beam_done
    inx
    cpx #25
    bne beam_row
beam_done:
    rts

draw_hud:
    lda #0
    sta DST
    lda draw_bank
    sta DST+1
    ldy #39
-   lda #32
    sta (DST),y
    lda #15
    sta COLOR_BACK,y
    dey
    bpl -
    ldx current
    ldy #0
    lda track_tens,x
    sta (DST),y
    iny
    lda track_ones,x
    sta (DST),y
    ldy #32
    lda bpm_0,x
    sta (DST),y
    iny
    lda bpm_1,x
    sta (DST),y
    iny
    lda bpm_2,x
    sta (DST),y
    ldy #36
    lda #2
    sta (DST),y
    iny
    lda #16
    sta (DST),y
    iny
    lda #13
    sta (DST),y
    lda title_offset_lo,x
    clc
    adc #<song_title
    sta SRC
    lda title_offset_hi,x
    adc #>song_title
    sta SRC+1
    ldy #23
    ldx #27
-   sty hud_index
    lda (SRC),y
    pha
    txa
    tay
    pla
    sta (DST),y
    ldy hud_index
    dex
    dey
    bpl -

    lda #<(24*40)
    sta DST
    lda draw_bank
    clc
    adc #>(24*40)
    sta DST+1
    ldy #39
-   lda #32
    sta (DST),y
    lda #14
    sta COLOR_BACK+24*40,y
    dey
    bpl -
    ldx scene
    lda scene_offsets,x
    tax
    ldy #0
-   lda scene_names,x
    sta (DST),y
    iny
    inx
    cpy #14
    bne -
    ldx bar
    ldy #16
    lda bar_tens+1,x
    sta (DST),y
    iny
    lda bar_ones+1,x
    sta (DST),y
    ldy #18
    lda #47
    sta (DST),y
    ldx current
    lda bar_count,x
    tax
    ldy #19
    lda bar_tens,x
    sta (DST),y
    iny
    lda bar_ones,x
    sta (DST),y
    lda bank0_sp_rp
    lsr
    lsr
    clc
    adc #23
    tax
    ldy #23
hud_beat:
    lda #113
    ; The active beat is painted after the four dim cells.
    sta (DST),y
    iny
    cpy #27
    bne hud_beat
    txa
    tay
    lda #114
    sta (DST),y
    lda #7
    sta COLOR_BACK+24*40,y
    ldx #2
hud_voice:
    ldy bank0_sp_bk,x
    lda bank0_sp_gate,y
    and #1
    beq hud_left
    lda bank0_sp_cfh,y
    lsr
    lsr
    tay
    lda pitch_levels,y
    clc
    adc #1
hud_left:
    clc
    adc #96
    pha
    txa
    clc
    adc #29
    tay
    pla
    sta (DST),y
    lda #3
    sta COLOR_BACK+24*40,y
    lda #0
    ldy mono
    bne hud_right                       ; (one SID: no bank 1)
    ldy bank1_sp_bk,x
    lda bank1_sp_gate,y
    and #1
    beq hud_right
    lda bank1_sp_cfh,y
    lsr
    lsr
    tay
    lda pitch_levels,y
    clc
    adc #1
hud_right:
    clc
    adc #96
    pha
    txa
    clc
    adc #33
    tay
    pla
    sta (DST),y
    lda #13
    sta COLOR_BACK+24*40,y
    dex
    bpl hud_voice
    lda paused
    beq +
    lda #8
    ldy #38
    sta (DST),y
+   lda autoplay
    beq +
    lda #1
    ldy #39
    sta (DST),y
+   rts

border_pulse: !byte 0,0,0,6,6,6,14,14,3
filename: !text "T01"
!ct scr
loading: !text "loading selected track             "
loading_end:
load_error: !text "load error. check disk and retry   "
load_error_end:
gfx_loading: !text "loading 3d atlas                      "
gfx_loading_end:
gfx_error: !text "graphics error. press r to retry      "
gfx_error_end:
!ct raw

; Bank 1 drives the second SID at $d420. With one SID there $d420 mirrors
; $d400, so bank 1 is neither initialised nor played (mono = 1).
right_init:
    lda mono
    bne +
    jmp RIGHT
+   rts
right_play:
    lda mono
    bne +
    jmp RIGHT+3
+   rts

; A second SID at $d420? Voice 3 of $d400 is held at zero by its test bit
; (its oscillator, $d41b, must read 0; if it does not, the readback is of no
; use and two SIDs are assumed). Then voice 3 of $d420 runs a sawtooth at the
; top frequency: on a mirror that write clears the test bit at $d412 and $d41b
; moves (mono = 1); with two chips it stays 0.
sid2_detect:
    lda #0
    sta mono
    lda #$28
    sta $d412                           ; $d400 voice 3: test bit, sawtooth
    jsr osc3
    bne sid2_done                       ; (no usable readback)
    lda #$ff
    sta $d42e
    sta $d42f                           ; $d420 voice 3: top frequency,
    lda #$20
    sta $d432                           ; sawtooth running
    jsr osc3
    beq sid2_done
    lda #1
    sta mono
sid2_done:
    lda #0                              ; quiet again
    sta $d412
    sta $d432
    sta $d42e
    sta $d42f
    sta $d40e
    sta $d40f
    rts
osc3:                                   ; A, Z: 256 reads of $d41b OR-ed
    lda #0
    ldx #0
-   ora $d41b
    dex
    bne -
    and #$ff
    rts

!ifdef TRACKMO {
; Keys of the full demo: SPACE ends the chapter, V the next scene on the next
; downbeat, H the HUD (CIA 1 matrix, new presses only).
tm_keys:
    lda #$7f                            ; column 7: SPACE = row 4
    sta $dc00
    lda $dc01
    and #$10
    eor #$10
    tax
    lda #$f7                            ; column 3: V = row 7, H = row 5
    sta $dc00
    lda $dc01
    eor #$ff
    and #$a0
    stx tm_now
    ora tm_now
    sta tm_now
    lda #$ff
    sta $dc00
    lda tm_now
    eor tm_held
    and tm_now                          ; new presses
    ldx tm_now
    stx tm_held
    tax
    and #$10
    beq +
    jmp tm_exit
+   txa
    and #$80
    beq +
    jsr queue_scene
+   txa
    and #$20
    beq +
    lda overlay
    eor #1
    sta overlay
+   rts
tm_now:  !byte 0
tm_held: !byte $ff                      ; (a key held from the part before is not new)

; Back to the kit: both SIDs quiet, sprites and the raster IRQ off, the
; screen off, VIC bank 0. The stub at $0100 depacks the kit again.
tm_exit:
    sei
    lda #0
    sta $d01a
    sta $d015
    sta $d418
    sta $d438
    sta $d020
    sta $d021
    lda #$ff
    sta $d019
    lda #$0b
    sta $d011
    lda $dd00
    ora #3
    sta $dd00
    lda #$15
    sta $d018
    lda #PORT_IO
    sta $01
    jmp $0100                           ; TM_RET
}
mono: !byte 0
drive: !byte 8
selected: !byte 0
current: !byte $ff
previous_song: !byte $ff
frame_clock: !byte 0
published: !byte 0
view: !byte 0
menu_ink: !byte 0
paused: !byte 0
redraw: !byte 0
audio_level: !byte FULL_VOLUME
audio_warmup: !byte 0                    ; two raster ticks at ADSR 0 on launch
autoplay: !byte 0
autoplay_due: !byte 0
scene: !byte 0
scene_age: !byte 0
bar: !byte 0
last_row: !byte $ff
kick: !byte 0
shade_base: !byte 0
art_count: !byte 0
back_page: !byte 4
flip_pending: !byte 0
draw_bank: !byte 0
cached_art: !word 0
cached_scene: !byte 0
gfx_ready: !byte 0
gfx_fault: !byte 0
gfx_index: !byte 0
gfx_name_offset: !byte 0
chunk_len: !word 0
chunk_next: !word 0
overlay: !byte 0
visible_overlay: !byte 0
render_stage: !byte 0
requested_scene: !byte $ff
wipe_active: !byte 0
wipe_clone: !byte 0
cached_wipe: !byte 0
wipe_row_index: !byte 0
row_age: !byte 0
row_half: !byte 0
hud_index: !byte 0
!ifdef TRACKMO {
!source "generated_tm/art.inc"
bank_a = 0                              ; the track's banks are put in place by build.py
bank_a_end = 0
bank_b = 0
bank_b_end = 0
} else {
!source "generated/art.inc"
bank_a: !binary "music/bank0.bin"
bank_a_end:
bank_b: !binary "music/bank1.bin"
bank_b_end:
}
    !align $ff, 0, 0
app_end:
!ifndef TM_PROBE {
!if app_end > ATLAS_START { !error "demo overlaps the 3D atlas" }
}
}
