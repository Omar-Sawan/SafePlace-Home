#pragma once
#include <array>
#include <chrono>
#include <cmath>
#include <deque>
#include <filesystem>
#include <fstream>
#include <functional>
#include <map>
#include <optional>
#include <string>
#include <vector>

namespace sp {
using Vec = std::array<double, 3>;
double norm(const Vec &v);
double angle(const Vec &a, const Vec &b);
double now();
std::string utc(double t);
std::string esc(const std::string &s);
std::string number(double x);
struct Config {
    std::map<std::string, std::string> values;
    explicit Config(const std::string &path);
    std::string text(const std::string &k, const std::string &fallback = "") const;
    double num(const std::string &k, double fallback) const;
    int integer(const std::string &k, int fallback) const;
    bool flag(const std::string &k, bool fallback = false) const;
    void validate() const;
};
struct Calibration {
    bool valid = false;
    double gas_v = NAN;
    Vec gravity{0, 0, 1};
    std::string captured_at;
    static Calibration load(const std::filesystem::path &path);
    void save(const std::filesystem::path &path) const;
};
// Local IPC ABI: both processes must use the same build. No external network ports.
struct Frame {
    uint32_t magic = 0x53504631, version = 2;
    uint64_t seq = 0;
    double timestamp = 0, uptime = 0, gas_v = NAN, gas_response_delta_v = NAN;
    double ax = NAN, ay = NAN, az = NAN, vibration_rms_g = NAN, vibration_peak_g = NAN,
           tilt_deg = NAN;
    uint32_t gas_ok = 0, accel_ok = 0, gas_ready = 0, tilt_valid = 0;
    uint32_t gas_alarm = 0, shaking_alarm = 0, tilt_alarm = 0, test_active = 0;
    uint32_t simulated = 0;
    uint32_t calibration_valid = 0, mq5_conditioned = 0, storage_ok = 1, outputs_active = 0;
    uint32_t gas_demo_mode = 0, gas_alarm_enabled = 0;
};
struct Transition {
    std::string type, state;
    double value;
};
class Latch {
    double high_, low_, on_, off_;
    std::optional<double> since_;
    bool active_ = false;

  public:
    Latch(double high, double low, double on, double off)
        : high_(high), low_(low), on_(on), off_(off) {}
    std::optional<bool> update(double t, std::optional<double> value);
    bool active() const {
        return active_;
    }
    void restore(bool active) {
        active_ = active;
        since_.reset();
    }
};
class Engine {
    Config cfg_;
    Calibration cal_;
    Latch gas_, shake_, tilt_;
    Vec gravity_{0, 0, 1};
    bool gravity_init_ = false;
    double last_t_ = -1, quiet_since_ = -1, last_accel_ = -1, last_gas_ = -1;
    std::deque<std::pair<double, double>> vibration_;
    Frame f_;

  public:
    Engine(const Config &c, const Calibration &cal);
    void gas(double t, double volts);
    void accel(double t, const Vec &v);
    std::vector<Transition> update(double t, bool gas_ok, bool accel_ok, bool gas_ready,
                                   bool demo_warmup_complete = false);
    Frame frame() const {
        return f_;
    }
    void restore(bool gas, bool shake, bool tilt) {
        gas_.restore(gas);
        shake_.restore(shake);
        tilt_.restore(tilt);
    }
};
struct Forecast {
    bool valid = false;
    std::string method = "insufficient_data", reason;
    double projected = NAN, slope_per_min = NAN, validation_mae = NAN, persistence_mae = NAN;
    size_t samples = 0;
    double span_s = 0;
};
Forecast forecast(const std::vector<std::pair<double, double>> &series, double horizon,
                  double min_value, double max_value);
std::string frame_json(const Frame &f, const std::string &device);
std::string csv_header();
std::string frame_csv(const Frame &f);
std::optional<Frame> parse_csv(const std::string &line);
class Store {
    std::filesystem::path dir_;

  public:
    explicit Store(std::filesystem::path dir);
    const std::filesystem::path &dir() const {
        return dir_;
    }
    void append_frame(const Frame &f, const std::string &device);
    void append_analysis(const std::string &json, double generated_at);
    void event(const Frame &f, const std::string &device, const std::string &session,
               const std::string &type, const std::string &state, double value,
               const std::string &detail = "");
    static void atomic(const std::filesystem::path &p, const std::string &contents);
};
// RAII hardware classes; simulation never constructs these.
class I2c {
    int fd_ = -1;

  public:
    explicit I2c(const std::string &path);
    ~I2c();
    void write(int addr, const std::vector<uint8_t> &bytes);
    std::vector<uint8_t> read(int addr, uint8_t reg, size_t count);
};
class Sensors {
    I2c bus_;
    int ads_, adxl_;
    bool ads_init_ = false, adxl_init_ = false;
    double ads_start_ = 0;

  public:
    explicit Sensors(const Config &c);
    std::optional<double> gas();
    std::optional<Vec> accel();
};
class Gpio {
    int chip_ = -1, out_ = -1, in_ = -1;

  public:
    explicit Gpio(const Config &c);
    ~Gpio();
    void output(bool led, bool buzzer);
    bool button();
};
} // namespace sp
