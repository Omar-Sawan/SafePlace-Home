#include "safeplace.hpp"
#include <cerrno>
#include <cstring>
#include <fcntl.h>
#include <linux/gpio.h>
#include <linux/i2c-dev.h>
#include <linux/i2c.h>
#include <stdexcept>
#include <sys/ioctl.h>
#include <unistd.h>

namespace sp {
static void fail(const std::string &what) {
    throw std::runtime_error(what + ": " + std::strerror(errno));
}
I2c::I2c(const std::string &p) {
    fd_ = ::open(p.c_str(), O_RDWR | O_CLOEXEC);
    if (fd_ < 0)
        fail("Open " + p);
}
I2c::~I2c() {
    if (fd_ >= 0)
        ::close(fd_);
}
void I2c::write(int a, const std::vector<uint8_t> &data) {
    i2c_msg m{};
    m.addr = a;
    m.len = static_cast<__u16>(data.size());
    m.buf = const_cast<uint8_t *>(data.data());
    i2c_rdwr_ioctl_data io{&m, 1};
    if (ioctl(fd_, I2C_RDWR, &io) != 1)
        fail("I2C write address " + std::to_string(a));
}
std::vector<uint8_t> I2c::read(int a, uint8_t reg, size_t n) {
    std::vector<uint8_t> out(n);
    i2c_msg m[2]{};
    m[0].addr = a;
    m[0].len = 1;
    m[0].buf = &reg;
    m[1].addr = a;
    m[1].flags = I2C_M_RD;
    m[1].len = static_cast<__u16>(n);
    m[1].buf = out.data();
    i2c_rdwr_ioctl_data io{m, 2};
    if (ioctl(fd_, I2C_RDWR, &io) != 2)
        fail("I2C read address " + std::to_string(a));
    return out;
}
Sensors::Sensors(const Config &c)
    : bus_(c.text("i2c_device", "/dev/i2c-1")), ads_(c.integer("ads_address", 0x48)),
      adxl_(c.integer("adxl_address", 0x53)) {}
std::optional<double> Sensors::gas() {
    try {
        if (!ads_init_) {
            // AIN0-to-GND; +/-4.096 V PGA; continuous; 128 samples/s; comparator off.
            bus_.write(ads_, {1, 0xC2, 0x83});
            ads_init_ = true;
            ads_start_ = now();
            return {};
        }
        if (now() - ads_start_ < .01)
            return {};
        auto x = bus_.read(ads_, 0, 2);
        int16_t raw = static_cast<int16_t>((x[0] << 8) | x[1]);
        return raw * .000125;
    } catch (...) {
        ads_init_ = false;
        throw;
    }
}
std::optional<Vec> Sensors::accel() {
    try {
        if (!adxl_init_) {
            if (bus_.read(adxl_, 0, 1)[0] != 0xE5)
                throw std::runtime_error("ADXL345 device ID mismatch");
            bus_.write(adxl_, {0x2D, 0});
            bus_.write(adxl_, {0x31, 0x08}); // full resolution, +/-2g
            bus_.write(adxl_, {0x2C, 0x0A}); // 100 Hz output data rate
            bus_.write(adxl_, {0x38, 0});    // bypass FIFO: approximate Linux userspace sampling
            bus_.write(adxl_, {0x2E, 0x80}); // enable DATA_READY status, no INT wire needed
            bus_.write(adxl_, {0x2D, 0x08});
            adxl_init_ = true;
            return {};
        }
        if (!(bus_.read(adxl_, 0x30, 1)[0] & 0x80))
            return {};
        auto d = bus_.read(adxl_, 0x32, 6);
        Vec v{};
        for (int i = 0; i < 3; i++)
            v[i] = static_cast<int16_t>((d[2 * i + 1] << 8) | d[2 * i]) * .0039;
        return v;
    } catch (...) {
        adxl_init_ = false;
        throw;
    }
}
Gpio::Gpio(const Config &c) {
    chip_ = ::open(c.text("gpio_chip", "/dev/gpiochip0").c_str(), O_RDONLY | O_CLOEXEC);
    if (chip_ < 0)
        fail("Open GPIO chip");
    try {
        gpio_v2_line_request req{};
        req.num_lines = 2;
        req.offsets[0] = c.integer("led_gpio", 17);
        req.offsets[1] = c.integer("buzzer_gpio", 27);
        std::strncpy(req.consumer, "safeplace-alarm", sizeof(req.consumer) - 1);
        req.config.flags = GPIO_V2_LINE_FLAG_OUTPUT;
        if (ioctl(chip_, GPIO_V2_GET_LINE_IOCTL, &req) < 0)
            fail("Request alarm GPIOs");
        out_ = req.fd;
        gpio_v2_line_request input{};
        input.num_lines = 1;
        input.offsets[0] = c.integer("button_gpio", 22);
        std::strncpy(input.consumer, "safeplace-test", sizeof(input.consumer) - 1);
        input.config.flags = GPIO_V2_LINE_FLAG_INPUT | GPIO_V2_LINE_FLAG_BIAS_PULL_UP;
        if (ioctl(chip_, GPIO_V2_GET_LINE_IOCTL, &input) < 0)
            fail("Request button GPIO");
        in_ = input.fd;
        output(false, false);
    } catch (...) {
        if (out_ >= 0)
            ::close(out_);
        ::close(chip_);
        throw;
    }
}
Gpio::~Gpio() {
    try {
        output(false, false);
    } catch (...) {
    }
    if (in_ >= 0)
        ::close(in_);
    if (out_ >= 0)
        ::close(out_);
    if (chip_ >= 0)
        ::close(chip_);
}
void Gpio::output(bool led, bool buzzer) {
    gpio_v2_line_values v{};
    v.mask = 3;
    v.bits = (led ? 1 : 0) | (buzzer ? 2 : 0);
    if (ioctl(out_, GPIO_V2_LINE_SET_VALUES_IOCTL, &v) < 0)
        fail("Set alarm outputs");
}
bool Gpio::button() {
    gpio_v2_line_values v{};
    v.mask = 1;
    if (ioctl(in_, GPIO_V2_LINE_GET_VALUES_IOCTL, &v) < 0)
        fail("Read button");
    return !(v.bits & 1);
}
} // namespace sp
