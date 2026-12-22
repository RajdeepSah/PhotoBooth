/*
 * A stand-in for libusb that makes one Canon SELPHY CP1500 appear to be
 * plugged in. Preloaded into Gutenprint's real CUPS backend, it lets the whole
 * print path run without a printer: every USB transfer the backend makes is
 * passed to the printer model in printer.py over a unix socket.
 *
 * Only the libusb calls that backend makes are implemented.
 *
 * Wire format, one request at a time:
 *   'W' u32 length, data   ->  u8 1            bulk write to the printer
 *   'R' u32 max            ->  u32 length, data  bulk read from the printer
 */
#include <libusb-1.0/libusb.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

#define EP_OUT 0x01
#define EP_IN 0x82

struct libusb_device { int unused; };
struct libusb_device_handle { int sock; };

static struct libusb_device printer;

static const struct libusb_device_descriptor device_descriptor = {
	.bLength = 18, .bDescriptorType = LIBUSB_DT_DEVICE, .bcdUSB = 0x0200,
	.bDeviceClass = LIBUSB_CLASS_PER_INTERFACE, .bMaxPacketSize0 = 64,
	.idVendor = 0x04a9, .idProduct = 0x3302,
	.iManufacturer = 1, .iProduct = 2, .iSerialNumber = 3,
	.bNumConfigurations = 1,
};

static const struct libusb_endpoint_descriptor endpoints[2] = {
	{ .bLength = 7, .bDescriptorType = LIBUSB_DT_ENDPOINT, .bEndpointAddress = EP_OUT,
	  .bmAttributes = LIBUSB_TRANSFER_TYPE_BULK, .wMaxPacketSize = 512 },
	{ .bLength = 7, .bDescriptorType = LIBUSB_DT_ENDPOINT, .bEndpointAddress = EP_IN,
	  .bmAttributes = LIBUSB_TRANSFER_TYPE_BULK, .wMaxPacketSize = 512 },
};

static const struct libusb_interface_descriptor altsetting = {
	.bLength = 9, .bDescriptorType = LIBUSB_DT_INTERFACE, .bNumEndpoints = 2,
	.bInterfaceClass = LIBUSB_CLASS_PRINTER, .bInterfaceSubClass = 1,
	.bInterfaceProtocol = 2, .endpoint = endpoints,
};

static const struct libusb_interface interface = { &altsetting, 1 };

static struct libusb_config_descriptor config = {
	.bLength = 9, .bDescriptorType = LIBUSB_DT_CONFIG, .bNumInterfaces = 1,
	.bConfigurationValue = 1, .interface = &interface,
};

static int dial(void)
{
	const char *path = getenv("FAKE_CP1500_SOCKET");
	struct sockaddr_un addr = { .sun_family = AF_UNIX };
	int sock;

	if (!path || strlen(path) >= sizeof(addr.sun_path))
		return -1;
	strcpy(addr.sun_path, path);
	sock = socket(AF_UNIX, SOCK_STREAM, 0);
	if (sock < 0)
		return -1;
	if (connect(sock, (struct sockaddr *)&addr, sizeof(addr))) {
		close(sock);
		return -1;
	}
	return sock;
}

static int put(int sock, const void *data, size_t len)
{
	const char *p = data;
	while (len) {
		ssize_t n = send(sock, p, len, MSG_NOSIGNAL);
		if (n <= 0)
			return -1;
		p += n;
		len -= n;
	}
	return 0;
}

static int get(int sock, void *data, size_t len)
{
	char *p = data;
	while (len) {
		ssize_t n = recv(sock, p, len, 0);
		if (n <= 0)
			return -1;
		p += n;
		len -= n;
	}
	return 0;
}

int LIBUSB_CALL libusb_init(libusb_context **ctx) { (void)ctx; return 0; }
void LIBUSB_CALL libusb_exit(libusb_context *ctx) { (void)ctx; }

const struct libusb_version *LIBUSB_CALL libusb_get_version(void)
{
	static const struct libusb_version v = { 1, 0, 0, 0, "", "fake CP1500" };
	return &v;
}

/* No socket to connect to means the printer is unplugged or switched off. */
ssize_t LIBUSB_CALL libusb_get_device_list(libusb_context *ctx, libusb_device ***list)
{
	int sock = dial();
	(void)ctx;
	*list = calloc(2, sizeof(**list));
	if (sock < 0)
		return 0;
	close(sock);
	(*list)[0] = &printer;
	return 1;
}

void LIBUSB_CALL libusb_free_device_list(libusb_device **list, int unref) { (void)unref; free(list); }

int LIBUSB_CALL libusb_get_device_descriptor(libusb_device *dev, struct libusb_device_descriptor *desc)
{
	(void)dev;
	*desc = device_descriptor;
	return 0;
}

int LIBUSB_CALL libusb_get_active_config_descriptor(libusb_device *dev, struct libusb_config_descriptor **out)
{
	(void)dev;
	*out = &config;
	return 0;
}

void LIBUSB_CALL libusb_free_config_descriptor(struct libusb_config_descriptor *c) { (void)c; }

int LIBUSB_CALL libusb_open(libusb_device *dev, libusb_device_handle **handle)
{
	int sock = dial();
	(void)dev;
	if (sock < 0)
		return LIBUSB_ERROR_NO_DEVICE;
	*handle = malloc(sizeof(**handle));
	(*handle)->sock = sock;
	return 0;
}

void LIBUSB_CALL libusb_close(libusb_device_handle *h) { close(h->sock); free(h); }
libusb_device *LIBUSB_CALL libusb_get_device(libusb_device_handle *h) { (void)h; return &printer; }
uint8_t LIBUSB_CALL libusb_get_bus_number(libusb_device *d) { (void)d; return 1; }
uint8_t LIBUSB_CALL libusb_get_port_number(libusb_device *d) { (void)d; return 1; }
int LIBUSB_CALL libusb_get_configuration(libusb_device_handle *h, int *c) { (void)h; *c = 1; return 0; }
int LIBUSB_CALL libusb_set_configuration(libusb_device_handle *h, int c) { (void)h; (void)c; return 0; }
int LIBUSB_CALL libusb_kernel_driver_active(libusb_device_handle *h, int i) { (void)h; (void)i; return 0; }
int LIBUSB_CALL libusb_detach_kernel_driver(libusb_device_handle *h, int i) { (void)h; (void)i; return 0; }
int LIBUSB_CALL libusb_claim_interface(libusb_device_handle *h, int i) { (void)h; (void)i; return 0; }
int LIBUSB_CALL libusb_release_interface(libusb_device_handle *h, int i) { (void)h; (void)i; return 0; }
int LIBUSB_CALL libusb_set_interface_alt_setting(libusb_device_handle *h, int i, int a) { (void)h; (void)i; (void)a; return 0; }

int LIBUSB_CALL libusb_get_string_descriptor_ascii(libusb_device_handle *h, uint8_t index, unsigned char *data, int length)
{
	static const char *const strings[] = { "", "Canon", "SELPHY CP1500", "FAKE0001" };
	(void)h;
	if (index > 3)
		return LIBUSB_ERROR_NOT_FOUND;
	return snprintf((char *)data, length, "%s", strings[index]);
}

/* The only control request made is for the IEEE 1284 device ID. */
int LIBUSB_CALL libusb_control_transfer(libusb_device_handle *h, uint8_t type, uint8_t request,
	uint16_t value, uint16_t index, unsigned char *data, uint16_t length, unsigned int timeout)
{
	static const char id[] = "MFG:Canon;CMD:URF;MDL:SELPHY CP1500;CLS:PRINTER;";
	int total = sizeof(id) - 1 + 2;
	(void)h; (void)type; (void)request; (void)value; (void)index; (void)timeout;
	if (length < total)
		return LIBUSB_ERROR_OVERFLOW;
	data[0] = total >> 8;
	data[1] = total & 0xff;
	memcpy(data + 2, id, sizeof(id) - 1);
	return total;
}

int LIBUSB_CALL libusb_bulk_transfer(libusb_device_handle *h, unsigned char endpoint,
	unsigned char *data, int length, int *transferred, unsigned int timeout)
{
	uint32_t len = length;
	uint8_t ok;
	(void)timeout;

	*transferred = 0;
	if (endpoint == EP_OUT) {
		if (put(h->sock, "W", 1) || put(h->sock, &len, 4) || put(h->sock, data, len) ||
		    get(h->sock, &ok, 1))
			return LIBUSB_ERROR_NO_DEVICE;
	} else {
		if (put(h->sock, "R", 1) || put(h->sock, &len, 4) || get(h->sock, &len, 4) ||
		    len > (uint32_t)length || get(h->sock, data, len))
			return LIBUSB_ERROR_NO_DEVICE;
	}
	*transferred = len;
	return 0;
}
