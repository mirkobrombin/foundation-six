/* SPDX-License-Identifier: MPL-2.0 */
/* Places a program with the runtime. Each part begins at a page, and the file has all bytes of the last page of
   those that can change, so that the program can show the file itself. */
ENTRY(_start)
SECTIONS {
    . = 0x400000;
    .text : { *(.text .text.*) }
    . = ALIGN(4096);
    .rodata : { *(.rodata .rodata.*) }
    . = ALIGN(4096);
    .data : { *(.got .got.plt) *(.data .data.*) . = ALIGN(4096); }
    .bss : { *(.bss .bss.*) *(COMMON) }
    .symtab 0 : { *(.symtab) }
    .strtab 0 : { *(.strtab) }
    .shstrtab 0 : { *(.shstrtab) }
    /DISCARD/ : { *(.debug_* .comment .eh_frame .eh_frame.* .note.*) }
}
