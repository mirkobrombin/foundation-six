/* SPDX-License-Identifier: MPL-2.0 */

/* The loader. PLACE is any address: the firmware moves it, see linux/tool/source/efi.fn. */
ENTRY(six_boot_start)
SECTIONS {
    six_boot_image = PLACE;
    . = PLACE + 0x1000;
    .text : { *(.text .text.*) }
    . = ALIGN(4096);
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
