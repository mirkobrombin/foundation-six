/* SPDX-License-Identifier: GPL-2.0 */
#ifndef __SIX_H
#define __SIX_H

/*
 * The desk: memory that this kernel shares with the program that serves its device to others. The same layout is
 * written down in cage/source/cage.fn.
 */
#define SIX_SET_BELL	0x5301
#define SIX_SET_OLDER	0x5302

#define SIX_PAGES	5
#define SIX_DISK_SLOTS	32
#define SIX_DISK_ROOM	131072
/* So many places for packets to send, and as many for those that come. */
#define SIX_NET_SLOTS	128
#define SIX_NET_ROOM	2048

enum { SIX_STARTING, SIX_READY, SIX_FAILED };
enum { SIX_DISK = 1, SIX_NET };
enum { SIX_READS_ONLY = 1 };
enum { SIX_FREE, SIX_ASKED, SIX_TAKEN, SIX_DONE };
enum { SIX_READ = 1, SIX_WRITE, SIX_FLUSH };

struct six_head {
	unsigned int state;
	unsigned int kind;
	unsigned long long sectors;
	unsigned int flags;
	unsigned int slots;
	unsigned char address[8];
	unsigned int news;
	unsigned int older;
};

struct six_slot {
	unsigned int state;
	unsigned int work;
	unsigned long long sector;
	unsigned int bytes;
	unsigned int answer;
	unsigned long long room;
	unsigned char rest[32];
};

/* What runs outside of the kernel, with the C library. */
int six_open(void **desk);
int six_bell(int desk, int what);
void six_quiet(int bell);
void six_wake(unsigned int *number);

#endif
