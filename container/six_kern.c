// SPDX-License-Identifier: GPL-2.0
/*
 * Takes work for the one device of this kernel from memory that it shares with a program outside, and gives it to
 * whatever driver found the device. There are no programs in here: this is the last thing that the kernel starts, and
 * it never returns.
 */
#include <linux/bio.h>
#include <linux/blkdev.h>
#include <linux/device.h>
#include <linux/etherdevice.h>
#include <linux/if_arp.h>
#include <linux/init.h>
#include <linux/interrupt.h>
#include <linux/netdevice.h>
#include <linux/reboot.h>
#include <linux/rtnetlink.h>
#include <linux/wait.h>
#include <irq_kern.h>
#include <irq_user.h>
#include <os.h>
#include <sigio.h>

#include "six.h"

static DECLARE_WAIT_QUEUE_HEAD(six_work);
static struct six_head *six_head;
static struct six_slot *six_slots;
static void *six_rooms[SIX_DISK_SLOTS];
static struct block_device *six_disk;
static void *six_net_rooms;
static struct net_device *six_card;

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
	    (work != SIX_FLUSH && (!bytes || bytes > SIX_DISK_ROOM || bytes % SECTOR_SIZE))) {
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

	for (i = 0; i < SIX_DISK_SLOTS; i++) {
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

/* Lets the other side ring when there is work. */
static int __init six_listen(int desk)
{
	int bell = six_bell(desk), err;

	if (bell < 0)
		return bell;
	err = um_request_irq(UM_IRQ_ALLOC, bell, IRQ_READ, six_interrupt, 0, "six", (void *)(long)bell);
	return err < 0 ? err : add_sigio_fd(bell);
}

static int __init six_serve_disk(int desk, dev_t dev)
{
	struct file *file;
	int i, err;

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

	for (i = 0; i < SIX_DISK_SLOTS; i++) {
		six_rooms[i] = (void *)__get_free_pages(GFP_KERNEL, get_order(SIX_DISK_ROOM));
		if (!six_rooms[i])
			return -ENOMEM;
		six_slots[i].room = __pa(six_rooms[i]);
	}

	err = six_listen(desk);
	if (err)
		return err;

	six_head->kind = SIX_DISK;
	six_head->sectors = bdev_nr_sectors(six_disk);
	six_head->slots = SIX_DISK_SLOTS;
	pr_info("six: %pg has %llu sectors\n", six_disk, six_head->sectors);
	six_state(&six_head->state, SIX_READY);

	for (;;)
		wait_event(six_work, six_take());
}

static void six_tell(void)
{
	smp_store_release(&six_head->news, six_head->news + 1);
	six_wake(&six_head->news);
}

/* Puts every packet that comes into the next empty place. Without one it is lost, as on a wire. */
static rx_handler_result_t six_came(struct sk_buff **skbs)
{
	static DEFINE_SPINLOCK(lock);
	static unsigned int next;
	struct sk_buff *skb = *skbs;
	struct six_slot *slot;
	unsigned long flags;

	skb_push(skb, ETH_HLEN);
	spin_lock_irqsave(&lock, flags);
	slot = &six_slots[SIX_NET_SLOTS + next];
	if (skb->len <= SIX_NET_ROOM && smp_load_acquire(&slot->state) == SIX_ASKED &&
	    !skb_copy_bits(skb, 0, six_net_rooms + (SIX_NET_SLOTS + next) * SIX_NET_ROOM, skb->len)) {
		slot->bytes = skb->len;
		smp_store_release(&slot->state, SIX_DONE);
		next = (next + 1) % SIX_NET_SLOTS;
		six_tell();
	}
	spin_unlock_irqrestore(&lock, flags);
	consume_skb(skb);
	return RX_HANDLER_CONSUMED;
}

static bool six_send(void)
{
	static unsigned int next;
	bool found = false;

	while (smp_load_acquire(&six_slots[next].state) == SIX_ASKED) {
		struct six_slot *slot = &six_slots[next];
		unsigned int bytes = READ_ONCE(slot->bytes);
		struct sk_buff *skb = NULL;

		if (bytes >= ETH_HLEN && bytes <= SIX_NET_ROOM)
			skb = netdev_alloc_skb(six_card, bytes + six_card->needed_tailroom);
		if (skb) {
			skb_put_data(skb, six_net_rooms + next * SIX_NET_ROOM, bytes);
			skb_reset_mac_header(skb);
			skb->protocol = eth_hdr(skb)->h_proto;
			skb_set_network_header(skb, ETH_HLEN);
			dev_queue_xmit(skb);
		}
		smp_store_release(&slot->state, SIX_DONE);
		next = (next + 1) % SIX_NET_SLOTS;
		found = true;
	}
	if (found)
		six_tell();
	return found;
}

static struct net_device *__init six_find_card(void)
{
	struct net_device *dev;

	for_each_netdev(&init_net, dev)
		if (dev->type == ARPHRD_ETHER && dev->dev.parent)
			return dev;
	return NULL;
}

static int __init six_serve_net(int desk)
{
	const netdev_features_t joined = NETIF_F_GRO | NETIF_F_GRO_HW | NETIF_F_LRO | NETIF_F_HW_VLAN_CTAG_RX;
	int i, err;

	six_net_rooms = (void *)__get_free_pages(GFP_KERNEL, get_order(2 * SIX_NET_SLOTS * SIX_NET_ROOM));
	if (!six_net_rooms)
		return -ENOMEM;
	for (i = 0; i < 2 * SIX_NET_SLOTS; i++)
		six_slots[i].room = __pa(six_net_rooms + i * SIX_NET_ROOM);

	/* Each packet has to come as it was on the wire. */
	rtnl_lock();
	six_card->wanted_features &= ~joined;
	netdev_update_features(six_card);
	err = netdev_rx_handler_register(six_card, six_came, NULL);
	if (!err)
		err = dev_open(six_card, NULL);
	rtnl_unlock();
	if (err)
		return err;
	err = six_listen(desk);
	if (err)
		return err;

	six_head->kind = SIX_NET;
	six_head->sectors = six_card->mtu;
	six_head->slots = 2 * SIX_NET_SLOTS;
	memcpy(six_head->address, six_card->dev_addr, ETH_ALEN);
	pr_info("six: %s has the address %pM\n", six_card->name, six_card->dev_addr);
	six_state(&six_head->state, SIX_READY);
	six_tell();

	for (;;)
		wait_event(six_work, six_send());
}

/* Whatever the driver found. */
static int __init six_serve(int desk)
{
	dev_t disk;

	wait_for_device_probe();
	disk = six_find_disk();
	if (disk)
		return six_serve_disk(desk, disk);
	rtnl_lock();
	six_card = six_find_card();
	rtnl_unlock();
	return six_card ? six_serve_net(desk) : -ENODEV;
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
	err = six_serve(desk);
	pr_err("six: no device to serve, %d\n", err);
	six_state(&six_head->state, SIX_FAILED);
	kernel_halt();
	return err;
}
late_initcall_sync(six_init);
