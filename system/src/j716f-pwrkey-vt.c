/*
 * j716f-pwrkey: 电源键改造成 Android 风格
 *   短按 (<1.5s)  -> 锁屏 + suspend；再按电源键唤醒
 *   长按 (>=1.5s) -> 弹出 GNOME 关机菜单
 *   （继续按住 8 秒以上由 PMIC 硬件强制断电，不受此程序控制）
 *
 * 需要独占电源键设备，否则 GNOME 也会响应
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <sys/ioctl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/time.h>
#include <unistd.h>

#define LONG_PRESS_MS 1500
#define BLANK_STATE "/run/j716f-screen-blank.state"

static long now_ms(void)
{
	struct timeval tv;
	gettimeofday(&tv, NULL);
	return tv.tv_sec * 1000L + tv.tv_usec / 1000;
}

static int display_is_off(void)
{
	FILE *f;
	char state[16] = { 0 };

	f = fopen("/sys/class/drm/card1-DSI-1/dpms", "r");
	if (!f)
		return 0;
	if (!fgets(state, sizeof(state), f)) {
		fclose(f);
		return 0;
	}
	fclose(f);
	return strncmp(state, "Off", 3) == 0;
}

static void wake_display(void)
{
	system("/usr/bin/python3 /usr/local/bin/j716f-wake-key.py "
	       ">/dev/null 2>&1");
}

static int screen_is_blanked(void)
{
	return access(BLANK_STATE, F_OK) == 0;
}

static int find_power_key(void)
{
	char path[64], name[128];
	int i;

	for (i = 0; i < 32; i++) {
		int fd;

		snprintf(path, sizeof(path), "/dev/input/event%d", i);
		fd = open(path, O_RDONLY | O_NONBLOCK);
		if (fd < 0)
			continue;
		memset(name, 0, sizeof(name));
		if (ioctl(fd, EVIOCGNAME(sizeof(name) - 1), name) < 0) {
			close(fd);
			continue;
		}
		if (strstr(name, "pwrkey") || strstr(name, "Power")) {
			fprintf(stderr, "power key: %s (%s)\n", path, name);
			return fd;
		}
		close(fd);
	}
	return -1;
}

int main(void)
{
	int fd, grabbed = 0;
	unsigned long long keybits[KEY_CNT / 64 + 1] = { 0 };
	int pressed = 0;
	long press_ms = 0;
	int awaiting_wake = 0;

	/* If a previous daemon died while the VT was blanked, restore it. */
	system("/usr/local/bin/j716f-screen-blank recover >/dev/null 2>&1");

	fd = find_power_key();
	if (fd < 0) {
		fprintf(stderr, "no power key found\n");
		return 1;
	}
	/*
	 * Keep the power key grabbed for the whole daemon lifetime.  Grabbing
	 * only after the first KEY_POWER-down races GNOME/libinput, which may
	 * already have consumed that event and wake the screen on its own.
	 */
	if (ioctl(fd, EVIOCGRAB, 1) == 0)
		grabbed = 1;
	else
		fprintf(stderr, "warning: EVIOCGRAB failed: %s\n", strerror(errno));

	if (ioctl(fd, EVIOCGBIT(EV_KEY, sizeof(keybits)), keybits) >= 0) {
		if (!(keybits[KEY_POWER / 64] & (1ULL << (KEY_POWER % 64))))
			fprintf(stderr, "warning: device has no KEY_POWER\n");
	}

	for (;;) {
		struct input_event ev;
		ssize_t n = read(fd, &ev, sizeof(ev));

		if (n != sizeof(ev)) {
			if (n < 0 && (errno == EAGAIN || errno == EINTR)) {
				usleep(50000);
				continue;
			}
			usleep(200000);
			continue;
		}
		if (ev.type != EV_KEY || ev.code != KEY_POWER)
			continue;

		/*
		 * After systemctl suspend returns (it can return before the
		 * actual sleep) the next power press is the wake gesture.
		 * It must not start another suspend.  Once its release is
		 * seen, make sure a DPMS-Off resume gets a uinput Shift.
		 */
		if (awaiting_wake) {
			if (ev.value == 1) {
				pressed = 1;
				press_ms = now_ms();
				fprintf(stderr, "power: down (wake press)\n");
			} else if (ev.value == 0) {
				pressed = 0;
				awaiting_wake = 0;
				usleep(300000);
				if (display_is_off()) {
					fprintf(stderr,
						"  -> wake display after resume\n");
					wake_display();
				}
				fprintf(stderr, "  -> wake press consumed\n");
			}
			continue;
		}

		if (ev.value == 1) {
			/* 按下：独占设备，避免 GNOME 同时响应 */
			if (!grabbed) {
				if (ioctl(fd, EVIOCGRAB, 1) == 0)
					grabbed = 1;
			}
			pressed = 1;
			press_ms = now_ms();
			fprintf(stderr, "power: down\n");
		} else if (ev.value == 0 && pressed) {
			long held = now_ms() - press_ms;

			pressed = 0;
			fprintf(stderr, "power: up (held %ldms)\n", held);
			if (held < LONG_PRESS_MS) {
				if (screen_is_blanked()) {
					int rc = system("/usr/local/bin/"
							"j716f-screen-blank unblank");
					fprintf(stderr,
						"  -> safe unblank rc=%d\n", rc);
				} else if (display_is_off()) {
					/*
					 * 息屏/休眠唤醒后 DPMS 是 Off；短按先把
					 * 显示唤醒（uinput 左 Shift），不要再让
					 * GNOME 的 greeter 去 lock-sessions。
					 */
					fprintf(stderr, "  -> wake display\n");
					wake_display();
				} else {
					/*
					 * DPMS/suspend resume is broken by a lost
					 * first PP0 done IRQ.  Do not touch DPMS:
					 * switch to an unused black VT instead.
					 */
					int rc = system("/usr/local/bin/"
							"j716f-screen-blank blank");
					fprintf(stderr,
						"  -> safe screen blank rc=%d\n", rc);
				}
			} else {
				fprintf(stderr, "  -> power menu\n");
				if (screen_is_blanked())
					system("/usr/local/bin/"
					       "j716f-screen-blank unblank");
				system("sudo -u j716f XDG_RUNTIME_DIR=/run/user/1000 "
				       "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus "
				       "gdbus call --session --dest org.gnome.SessionManager "
				       "--object-path /org/gnome/SessionManager "
				       "--method org.gnome.SessionManager.Shutdown >/dev/null 2>&1");
			}
			/*
			 * Do NOT release EVIOCGRAB after a press.  Releasing it
			 * lets GNOME see the next key-up/press and creates a
			 * race; keep the whole-lifetime grab described above.
			 */
		}
	}
}
