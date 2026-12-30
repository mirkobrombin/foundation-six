/* SPDX-License-Identifier: MPL-2.0 */
ENTRY(_start)
SECTIONS {
    . = 0x70000000;
    .text : { *(.text .text.*) }
    . = ALIGN(4096);
    six_part_text_end = .;
    .shared : { *(.shared) }
    .rodata : { *(.rodata .rodata.*) }
    . = ALIGN(4096);
    .got : { *(.got .got.plt) }
    .data : { *(.data .data.*) }
    .bss : { *(.bss .bss.*) *(COMMON) }
    .symtab 0 : { *(.symtab) }
    .strtab 0 : { *(.strtab) }
    .shstrtab 0 : { *(.shstrtab) }
    /DISCARD/ : { *(.debug_* .comment .eh_frame .eh_frame.* .note.*) }
}
