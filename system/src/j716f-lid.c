/*
 * j716f-lid: 键盘套合盖检测（按 VID:PID 动态查找 hidraw）
 *
 * 键盘套 17EF:610B 在合上/打开时发送 report ID 0x06 的厂商报告：
 *   06 21 0d 10 06 XX 08   ← 合上   (byte1 bit5 = 1)
 *   06 01 0d 10 06 XX 08   ← 打开   (byte1 bit5 = 0)
 *
 * 合盖 → 背光降到 DIM_LEVEL（面板保持供电，已验证安全）
 * 开盖 → 恢复原亮度
 * 同时上报 SW_LID（当前 logind/GSD 均已配置为不响应）
 */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <linux/uinput.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define HIDRAW_DIR "/sys/class/hidraw"
#define BACKLIGHT_DIR "/sys/class/backlight"
#define DIM_LEVEL 1
#define WANT_ID "000017EF:0000610B"

static char bl_path[256];
static char hid_path[64];
static int saved_brightness = -1;

static int file_contains(const char *path, const char *needle)
{
	char buf[512];
	int fd, n;

	fd = open(path, O_RDONLY);
	if (fd < 0)
		return 0;
	n = read(fd, buf, sizeof(buf) - 1);
	close(fd);
	if (n <= 0)
		return 0;
	buf[n] = 0;
	return strstr(buf, needle) != NULL;
}

static int find_hidraw(void)
{
	DIR *d = opendir(HIDRAW_DIR);
	struct dirent *de;

	hid_path[0] = 0;
	if (!d)
		return 0;
	while ((de = readdir(d))) {
		char uevent[320];
		char devpath[64];

		if (strncmp(de->d_name, "hidraw", 6))
			continue;
		snprintf(uevent, sizeof(uevent), "%s/%s/device/uevent",
			 HIDRAW_DIR, de->d_name);
		if (!file_contains(uevent, WANT_ID))
			continue;
		snprintf(devpath, sizeof(devpath), "/dev/%s", de->d_name);
		snprintf(hid_path, sizeof(hid_path), "%s", devpath);
		break;
	}
	closedir(d);
	return hid_path[0] != 0;
}

static int find_backlight(void)
{
	DIR *d = opendir(BACKLIGHT_DIR);
	struct dirent *de;

	bl_path[0] = 0;
	if (!d)
		return 0;
	while ((de = readdir(d))) {
		if (de->d_name[0] == '.')
			continue;
		snprintf(bl_path, sizeof(bl_path), "%s/%s/brightness",
			 BACKLIGHT_DIR, de->d_name);
		if (access(bl_path, R_OK | W_OK) == 0)
			break;
		bl_path[0] = 0;
	}
	closedir(d);
	return bl_path[0] != 0;
}

static int read_brightness(void)
{
	int fd, n, v = -1;
	char buf[32];

	if (!bl_path[0])
		return -1;
	fd = open(bl_path, O_RDONLY);
	if (fd < 0)
		return -1;
	n = read(fd, buf, sizeof(buf) - 1);
	close(fd);
	if (n > 0) {
		buf[n] = 0;
		v = atoi(buf);
	}
	return v;
}

static void write_brightness(int v)
{
	int fd, n, r;
	char buf[32];

	if (!bl_path[0])
		return;
	fd = open(bl_path, O_WRONLY);
	if (fd < 0) {
		fprintf(stderr, "  open brightness: %s\n", strerror(errno));
		return;
	}
	n = snprintf(buf, sizeof(buf), "%d\n", v);
	r = write(fd, buf, n);
	if (r != n)
		fprintf(stderr, "  write brightness(%d): r=%d %s\n",
			v, r, strerror(errno));
	close(fd);
}

static int open_uinput(void)
{
	int fd;
	struct uinput_setup usetup;

	fd = open("/dev/uinput", O_WRONLY | O_NONBLOCK);
	if (fd < 0)
		return -1;
	ioctl(fd, UI_SET_EVBIT, EV_SW);
	ioctl(fd, UI_SET_SWBIT, SW_LID);
	memset(&usetup, 0, sizeof(usetup));
	usetup.id.bustype = BUS_I2C;
	usetup.id.vendor = 0x17ef;
	usetup.id.product = 0x610b;
	strcpy(usetup.name, "J716F Lid Switch");
	if (ioctl(fd, UI_DEV_SETUP, &usetup) < 0 ||
	    ioctl(fd, UI_DEV_CREATE) < 0) {
		close(fd);
		return -1;
	}
	return fd;
}

static void emit_sw(int fd, int value)
{
	struct input_event ev;

	memset(&ev, 0, sizeof(ev));
	ev.type = EV_SW;
	ev.code = SW_LID;
	ev.value = value;
	if (write(fd, &ev, sizeof(ev)) < 0)
		return;
	memset(&ev, 0, sizeof(ev));
	ev.type = EV_SYN;
	ev.code = SYN_REPORT;
	if (write(fd, &ev, sizeof(ev)) < 0)
		return;
}

int main(void)
{
	int hid = -1, uin, last = 0;
	unsigned char buf[64];

	if (!find_backlight())
		fprintf(stderr, "no backlight found\n");
	else
		fprintf(stderr, "backlight: %s\n", bl_path);

	uin = open_uinput();
	if (uin < 0) {
		perror("uinput");
		return 1;
	}
	usleep(200000);
	emit_sw(uin, 0);

	for (;;) {
		struct pollfd pfd;
		ssize_t n;
		int rc;

		if (hid < 0) {
			if (!find_hidraw()) {
				sleep(2);
				continue;
			}
			hid = open(hid_path, O_RDONLY | O_NONBLOCK);
			if (hid < 0) {
				fprintf(stderr, "open %s: %s\n",
					hid_path, strerror(errno));
				sleep(2);
				continue;
			}
			fprintf(stderr, "hidraw: %s\n", hid_path);
		}

		pfd.fd = hid;
		pfd.events = POLLIN;
		rc = poll(&pfd, 1, 2000);
		if (rc < 0) {
			if (errno == EINTR)
				continue;
			close(hid);
			hid = -1;
			continue;
		}
		if (rc == 0)
			continue;

		n = read(hid, buf, sizeof(buf));
		if (n <= 0) {
			if (n < 0 && (errno == EAGAIN || errno == EINTR))
				continue;
			/* 设备可能被拔掉，重新查找 */
			close(hid);
			hid = -1;
			continue;
		}
		if (n < 7 || buf[0] != 0x06)
			continue;

		{
			int closed = (buf[1] & 0x20) ? 1 : 0;

			if (closed == last)
				continue;
			last = closed;

			if (closed) {
				saved_brightness = read_brightness();
				fprintf(stderr, "lid closed (saved %d) raw=%02x %02x %02x %02x %02x %02x\n",
					saved_brightness, buf[0], buf[1], buf[2],
					buf[3], buf[4], buf[5]);
				emit_sw(uin, 1);
				write_brightness(DIM_LEVEL);
			} else {
				fprintf(stderr, "lid open (restore %d) raw=%02x %02x %02x %02x %02x %02x\n",
					saved_brightness, buf[0], buf[1], buf[2],
					buf[3], buf[4], buf[5]);
				if (saved_brightness > 0)
					write_brightness(saved_brightness);
				saved_brightness = -1;
				emit_sw(uin, 0);
			}
		}
	}
}
