; OUT OF THIS WORLD / 6510 music demo
; SID banks $1100/$3000, VIC screen $4800, font $5000, staging $6000,
; relocated program $7100-$b4ff. Standalone disk, outside the trackmo.
SCREEN = $4800
SCREEN_ALT = $4c00
COLOR = $d800
COLOR_DELTA = (COLOR-SCREEN)/256
FONT = $5000
FRAMEBUF = $0500
STAGE = $6000
APP = $7100
LEFT = $1100
ROW_TIMER = bank0_sp_rt
KICK_TAIL = 8
RIGHT = $3000
SRC = $fb
DST = $fd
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

image:
!pseudopc APP {
app_start:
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
    lda #$33
    sta $01
    +move $d000, FONT, $0800
    lda #$36
    sta $01
    +move glyph_art, FONT + 96 * 8, glyph_end - glyph_art
    +move logo_art, FONT + 192 * 8, logo_end - logo_art
    +move mesh_lo, FONT + 118 * 8, mesh_lo_end - mesh_lo
    +move mesh_hi, FONT + 236 * 8, mesh_hi_end - mesh_hi
    lda #<bank_nmi
    sta $fffa
    lda #>bank_nmi
    sta $fffb
    jsr paint_menu
    lda #$1b
    sta $d011
    cli
    jsr load_graphics
main:
    jsr wait_frame
    lda flip_pending
    beq frame_ready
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
frame_ready:
    lda current
    bmi poll_keys
    lda paused
    bne poll_keys
    jsr LEFT+3
    jsr RIGHT+3
    jsr observe
poll_keys:
    jsr $ffe4
    beq maybe_draw
    jsr keys
maybe_draw:
    lda view
    beq main
    lda paused
    bne main
    lda wipe_clone
    beq dispatch_frame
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
    jmp main
frame_prepare:
    jsr prepare_art
    lda cache_valid
    beq frame_yield
    lda cached_wipe
    beq frame_clear
    lda #1
    sta render_stage
frame_yield:
    jmp main
frame_clear:
    jsr clear_art
    lda #2
    sta render_stage
    jmp main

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
    lda #$36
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
    ldx #gfx_error_end-gfx_error-1
-   lda gfx_error,x
    sta SCREEN+21*40+2,x
    lda #10
    sta COLOR+21*40+2,x
    dex
    bpl -
    rts

wait_frame:
    bit $d011
    bpl wait_frame
wait_top:
    bit $d011
    bmi wait_top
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
    cmp #'A'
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
    bne +
    lda overlay
    eor #1
    sta overlay
    jmp redraw_if_paused
+   cmp #'T'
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
    bne keys_done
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
    jsr mute
    lda #$ff
    sta current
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
    sta kick
    sta render_stage
    sta phase
    sta row_age
    lda #$ff
    sta last_row
    sta requested_scene
    ldx selected
    stx current
    lda initial_scene,x
    sta scene
    jsr LEFT
    jsr RIGHT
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
    sta $d418
    sta $d438
    sta $d020
    rts
pause_toggle:
    lda paused
    eor #1
    sta paused
    beq resume_song
    jsr mute
    jmp redraw_if_paused
resume_song:
    lda bank0_sp_fm
    ora bank0_sp_vol
    sta $d418
    lda bank1_sp_fm
    ora bank1_sp_vol
    sta $d438
    rts

redraw_if_paused:
    lda paused
    beq redraw_done
    jsr prepare_art
    jsr clear_art
    jsr art
redraw_done:
    rts

observe:
    lda bank0_sp_pp
    beq accent
    lda bank1_sp_pp
    beq accent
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
    jmp next_track
scene_sync:
    lda bar
    and #7
    bne activate_scene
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
    sta phase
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
+   jmp highlight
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
    lda #1
    sta view
    lda #0
    sta flip_pending
    sta cache_valid
    sta render_stage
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
    lda gfx_ready
    beq prepare_done
    lda #0
    sta cached_wipe
    lda wipe_active
    beq +
    lda bank0_sp_rp
    asl
    asl
    clc
    adc #2
    ldx row_age
    cpx row_half
    bcc set_clip
    adc #1
set_clip:
    sta cached_wipe
+   lda paused
    bne fixed_phase
    inc phase
    lda phase
    cmp #SCENE_FRAMES
    bcc fixed_phase
    lda #0
    sta phase
fixed_phase:
    ldx scene
    stx cached_scene
    lda scene_start,x
    clc
    adc phase
    tay
    lda art_lo,y
    sta SRC
    lda art_hi,y
    sta SRC+1
    +ptr DST, FRAMEBUF
    php
    sei
    lda #$34
    sta $01
    ldx art_size_hi,y
    lda art_size_lo,y
    jsr copy
    lda #$36
    sta $01
    plp
    lda #1
    sta cache_valid
prepare_done:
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
    sta SRC
    lda wipe_rows_hi,x
    pha
    clc
    adc draw_bank
    sta DST+1
    cpy #40
    bcc wipe_beam
    pla
    ldy #40
    bne wipe_erase
wipe_beam:
    pla
    clc
    adc #>COLOR
    sta SRC+1
    lda #117
    sta (DST),y
    lda #3
    ldx kick
    cpx #2
    bcc +
    lda #7
+   sta (SRC),y
    ldx wipe_row_index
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
    lda cache_valid
    bne +
    rts
+   lda #<point_ink
    ldx #>point_ink
    ldy cached_wipe
    beq +
    lda #<point_gate
    ldx #>point_gate
+   sta point_branch+1
    stx point_branch+2
    ldy cached_scene
    lda palette_offsets,y
    ldx kick
    cpx #3
    bcc +
    adc #7
    cpx #6
    bcc +
    adc #7
+   sta shade_base
    +ptr SRC, FRAMEBUF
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
    adc #>COLOR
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
    lda FRAMEBUF,y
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
    lda FRAMEBUF,y
art_char:
    sta SCREEN,x
art_ink:
    lda #0
art_color:
    sta COLOR,x
point_skip:
    iny
art_end:
    cpy #0
    bne art_points
    jmp art_group
art_complete:
    lda overlay
    beq +
    jsr draw_hud
+   lda #1
    sta flip_pending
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
    sta COLOR,y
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
    sta COLOR+24*40,y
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
    ldx #0
hud_voice:
    ldy bank0_sp_bk,x
    lda bank0_sp_gate,y
    and #1
    clc
    adc #113
    pha
    txa
    clc
    adc #29
    tay
    pla
    sta (DST),y
    ldy bank1_sp_bk,x
    lda bank1_sp_gate,y
    and #1
    clc
    adc #113
    pha
    txa
    clc
    adc #33
    tay
    pla
    sta (DST),y
    inx
    cpx #3
    bne hud_voice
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
gfx_error: !text "graphics load error. music ready     "
gfx_error_end:
!ct raw

drive: !byte 8
selected: !byte 0
current: !byte $ff
view: !byte 0
menu_ink: !byte 0
paused: !byte 0
autoplay: !byte 0
scene: !byte 0
phase: !byte 0
bar: !byte 0
last_row: !byte $ff
kick: !byte 0
shade_base: !byte 0
art_count: !byte 0
back_page: !byte 4
flip_pending: !byte 0
draw_bank: !byte 0
cache_valid: !byte 0
cached_scene: !byte 0
gfx_ready: !byte 0
gfx_index: !byte 0
gfx_name_offset: !byte 0
chunk_len: !word 0
chunk_next: !word 0
overlay: !byte 0
render_stage: !byte 0
requested_scene: !byte $ff
wipe_active: !byte 0
wipe_clone: !byte 0
cached_wipe: !byte 0
wipe_row_index: !byte 0
row_age: !byte 0
row_half: !byte 0
hud_index: !byte 0
!source "generated/art.inc"
bank_a: !binary "music/bank0.bin"
bank_a_end:
bank_b: !binary "music/bank1.bin"
bank_b_end:
    !align $ff, 0, 0
app_end:
!if app_end > $b500 { !error "demo overlaps the 3D atlas" }
}
