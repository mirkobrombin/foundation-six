// SPDX-License-Identifier: GPL-2.0
/*
 * Takes work for the one disk of this kernel from memory that it shares with a program outside, and gives it to
 * whatever driver found the disk. There are no programs in here: this is the last thing that the kernel starts, and it
 * never returns.
 */
#include <linux/bio.h>
#include <linux/blkdev.h>
#include <linux/device.h>
#include <linux/init.h>
#include <linux/interrupt.h>
#include <linux/reboot.h>
#include <linux/wait.h>
#include <irq_kern.h>
#include <irq_user.h>
#include <os.h>
#include <sigio.h>

#include "six.h"

static DECLARE_WAIT_QUEUE_HEAD(six_work);
static struct six_head *six_head;
static struct six_slot *six_slots;
static void *six_rooms[SIX_SLOTS];
static struct block_device *six_disk;

static void six_state(unsigned int *state, unsigned int value)
{
	smp_store_release(state, value);
	six_wake(state);
}

static irqreturn_t six_interrupt(int irq, void *bell)
{
	six_quiet((long)bell);
	wake_up(&six_work);
	return IRQ_HANDLED;
}

static void six_done(struct bio *bio)
{
	struct six_slot *slot = bio->bi_private;

	slot->answer = bio->bi_status ? 1 : 0;
	bio_put(bio);
	six_state(&slot->state, SIX_DONE);
}

static void six_begin(int index)
{
	struct six_slot *slot = &six_slots[index];
	unsigned int work = READ_ONCE(slot->work), bytes = READ_ONCE(slot->bytes);
	blk_opf_t opf = work == SIX_READ ? REQ_OP_READ : REQ_OP_WRITE;
	struct bio *bio;

	if (work < SIX_READ || work > SIX_FLUSH ||
	    (work != SIX_FLUSH && (!bytes || bytes > SIX_ROOM || bytes % SECTOR_SIZE))) {
		slot->answer = 1;
		six_state(&slot->state, SIX_DONE);
		return;
	}
	if (work == SIX_FLUSH)
		opf |= REQ_PREFLUSH;
	bio = bio_alloc(six_disk, work == SIX_FLUSH ? 0 : 1, opf, GFP_KERNEL);
	bio->bi_private = slot;
	bio->bi_end_io = six_done;
	if (work != SIX_FLUSH) {
		bio->bi_iter.bi_sector = READ_ONCE(slot->sector);
		bio_add_virt_nofail(bio, six_rooms[index], bytes);
	}
	submit_bio(bio);
}

static bool six_take(void)
{
	bool found = false;
	int i;

	for (i = 0; i < SIX_SLOTS; i++) {
		if (cmpxchg(&six_slots[i].state, SIX_ASKED, SIX_TAKEN) != SIX_ASKED)
			continue;
		found = true;
		six_begin(i);
	}
	return found;
}

/* The first disk that has any bytes. */
static dev_t six_find_disk(void)
{
	struct class_dev_iter iter;
	struct device *dev;
	dev_t found = 0;

	class_dev_iter_init(&iter, &block_class, NULL, &disk_type);
	while (!found && (dev = class_dev_iter_next(&iter)))
		if (get_capacity(dev_to_disk(dev)))
			found = dev->devt;
	class_dev_iter_exit(&iter);
	return found;
}

static int __init six_serve_disk(int desk)
{
	struct file *file;
	dev_t dev;
	int bell, i, err;

	wait_for_device_probe();
	dev = six_find_disk();
	if (!dev)
		return -ENODEV;
	file = bdev_file_open_by_dev(dev, BLK_OPEN_READ | BLK_OPEN_WRITE, NULL, NULL);
	if (IS_ERR(file)) {
		file = bdev_file_open_by_dev(dev, BLK_OPEN_READ, NULL, NULL);
		if (IS_ERR(file))
			return PTR_ERR(file);
		six_head->flags = SIX_READS_ONLY;
	}
	six_disk = file_bdev(file);
	if (bdev_read_only(six_disk))
		six_head->flags = SIX_READS_ONLY;

	for (i = 0; i < SIX_SLOTS; i++) {
		six_rooms[i] = (void *)__get_free_pages(GFP_KERNEL, get_order(SIX_ROOM));
		if (!six_rooms[i])
			return -ENOMEM;
		six_slots[i].room = __pa(six_rooms[i]);
	}

	bell = six_bell(desk);
	if (bell < 0)
		return bell;
	err = um_request_irq(UM_IRQ_ALLOC, bell, IRQ_READ, six_interrupt, 0, "six", (void *)(long)bell);
	if (err < 0)
		return err;
	err = add_sigio_fd(bell);
	if (err)
		return err;

	six_head->kind = SIX_DISK;
	six_head->sectors = bdev_nr_sectors(six_disk);
	six_head->slots = SIX_SLOTS;
	pr_info("six: %pg has %llu sectors\n", six_disk, six_head->sectors);
	six_state(&six_head->state, SIX_READY);

	for (;;)
		wait_event(six_work, six_take());
}

static int __init six_init(void)
{
	void *memory;
	int desk = six_open(&memory), err;

	/* Without a desk this is an ordinary kernel. */
	if (desk < 0)
		return 0;
	six_head = memory;
	six_slots = memory + PAGE_SIZE;
	err = six_serve_disk(desk);
	pr_err("six: no disk to serve, %d\n", err);
	six_state(&six_head->state, SIX_FAILED);
	kernel_halt();
	return err;
}
late_initcall_sync(six_init);
