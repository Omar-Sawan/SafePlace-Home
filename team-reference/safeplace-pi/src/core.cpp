#include "safeplace.hpp"
#include <algorithm>
#include <cerrno>
#include <cstring>
#include <ctime>
#include <fcntl.h>
#include <iomanip>
#include <numeric>
#include <sstream>
#include <stdexcept>
#include <unistd.h>

namespace sp {
double norm(const Vec &v) {
    return std::sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
}
double angle(const Vec &a, const Vec &b) {
    double n = norm(a) * norm(b);
    if (n < 1e-9)
        return NAN;
    double d = std::inner_product(a.begin(), a.end(), b.begin(), 0.0) / n;
    return std::acos(std::clamp(d, -1.0, 1.0)) * 180.0 / std::acos(-1.0);
}
double now() {
    return std::chrono::duration<double>(std::chrono::system_clock::now().time_since_epoch())
        .count();
}
std::string utc(double t) {
    auto sec = static_cast<time_t>(t);
    std::tm tm{};
    gmtime_r(&sec, &tm);
    char buf[32];
    std::strftime(buf, sizeof(buf), "%Y-%m-%dT%H:%M:%SZ", &tm);
    return buf;
}
std::string esc(const std::string &s) {
    std::ostringstream o;
    o << '"';
    for (unsigned char c : s) {
        switch (c) {
        case '"':
            o << "\\\"";
            break;
        case '\\':
            o << "\\\\";
            break;
        case '\n':
            o << "\\n";
            break;
        case '\r':
            o << "\\r";
            break;
        case '\t':
            o << "\\t";
            break;
        default:
            if (c < 32)
                o << "\\u" << std::hex << std::setw(4) << std::setfill('0') << int(c) << std::dec;
            else
                o << c;
        }
    }
    o << '"';
    return o.str();
}
std::string number(double x) {
    if (!std::isfinite(x))
        return "null";
    std::ostringstream o;
    o << std::setprecision(10) << x;
    return o.str();
}
static std::string trim(std::string s) {
    auto a = s.find_first_not_of(" \t\r\n");
    if (a == s.npos)
        return "";
    return s.substr(a, s.find_last_not_of(" \t\r\n") - a + 1);
}
Config::Config(const std::string &path) {
    std::ifstream in(path);
    if (!in)
        throw std::runtime_error("Cannot open config: " + path);
    std::string line;
    while (std::getline(in, line)) {
        line = trim(line);
        if (line.empty() || line[0] == '#')
            continue;
        auto p = line.find('=');
        if (p == line.npos)
            throw std::runtime_error("Invalid config line: " + line);
        auto k = trim(line.substr(0, p));
        if (values.count(k))
            throw std::runtime_error("Duplicate config key: " + k);
        values[k] = trim(line.substr(p + 1));
    }
    validate();
}
std::string Config::text(const std::string &k, const std::string &f) const {
    auto i = values.find(k);
    return i == values.end() ? f : i->second;
}
double Config::num(const std::string &k, double f) const {
    auto i = values.find(k);
    if (i == values.end())
        return f;
    size_t end = 0;
    double n = std::stod(i->second, &end);
    if (end != i->second.size() || !std::isfinite(n))
        throw std::runtime_error("Invalid number: " + k);
    return n;
}
int Config::integer(const std::string &k, int f) const {
    auto i = values.find(k);
    if (i == values.end())
        return f;
    size_t end = 0;
    long n = std::stol(i->second, &end, 0);
    if (end != i->second.size() || n < 0 || n > 1000000)
        throw std::runtime_error("Invalid integer: " + k);
    return static_cast<int>(n);
}
bool Config::flag(const std::string &k, bool f) const {
    auto v = text(k, f ? "true" : "false");
    if (v != "true" && v != "false")
        throw std::runtime_error("Expected true/false: " + k);
    return v == "true";
}
void Config::validate() const {
    const std::vector<std::string> allowed = {
        "device_id",       "data_dir",           "i2c_device",      "gpio_chip",
        "ads_address",     "adxl_address",       "led_gpio",        "buzzer_gpio",
        "button_gpio",     "mq5_conditioned",    "gas_warmup_s",    "gas_high_v",
        "gas_clear_v",     "gas_confirm_s",      "gas_clear_s",     "shaking_high_g",
        "shaking_clear_g", "shaking_confirm_s",  "shaking_clear_s", "tilt_high_deg",
        "tilt_clear_deg",  "tilt_confirm_s",     "tilt_clear_s",    "quiet_rms_g",
        "tilt_settle_s",   "forecast_horizon_s", "gas_demo_mode"};
    for (auto &kv : values)
        if (std::find(allowed.begin(), allowed.end(), kv.first) == allowed.end())
            throw std::runtime_error("Unknown config key: " + kv.first);
    for (auto stem : {"gas", "shaking", "tilt"}) {
        std::string s = stem, unit = s == "gas" ? "v" : s == "tilt" ? "deg" : "g";
        double hi = num(s + "_high_" + unit, s == "gas" ? 1.5 : s == "tilt" ? 5 : .06);
        double lo = num(s + "_clear_" + unit, s == "gas" ? 1.2 : s == "tilt" ? 3 : .03);
        if (lo < 0 || hi <= lo || num(s + "_confirm_s", 2) <= 0 || num(s + "_clear_s", 3) <= 0)
            throw std::runtime_error("Invalid hysteresis/dwell for " + s);
    }
    if (num("gas_high_v", 1.5) > 3.3 || num("tilt_high_deg", 5) > 180 ||
        num("gas_warmup_s", 120) < 0 || num("quiet_rms_g", .025) <= 0 ||
        num("tilt_settle_s", 3) < 1 || num("forecast_horizon_s", 30) < 1 ||
        num("forecast_horizon_s", 30) > 60)
        throw std::runtime_error("Invalid voltage, warmup, quiet gate or forecast horizon");
    int a = integer("led_gpio", 17), b = integer("buzzer_gpio", 27), c = integer("button_gpio", 22);
    if (a > 27 || b > 27 || c > 27 || a == b || a == c || b == c || a < 4 || b < 4 || c < 4)
        throw std::runtime_error("GPIOs must be distinct BCM offsets 4..27; preserve I2C pins");
    for (auto k : {"ads_address", "adxl_address"})
        if (integer(k, 0x48) < 3 || integer(k, 0x48) > 0x77)
            throw std::runtime_error("Invalid I2C address");
    (void)flag("mq5_conditioned");
    (void)flag("gas_demo_mode");
}
Calibration Calibration::load(const std::filesystem::path &p) {
    Calibration c;
    std::ifstream in(p);
    if (!in)
        return c;
    // This file is a small fixed-format record, never an automatic startup baseline.
    std::string gas_token;
    if (!(in >> gas_token >> c.gravity[0] >> c.gravity[1] >> c.gravity[2] >> c.captured_at))
        throw std::runtime_error("Malformed calibration file: " + p.string());
    // Older files begin with a numeric gas baseline; independent tilt references
    // use a literal token rather than inventing a zero gas baseline.
    if (gas_token != "tilt-only") {
        size_t end = 0;
        c.gas_v = std::stod(gas_token, &end);
        if (end != gas_token.size() || !std::isfinite(c.gas_v) || c.gas_v < 0 || c.gas_v > 3.3)
            throw std::runtime_error("Invalid gas calibration value");
    }
    if (norm(c.gravity) < .8 || norm(c.gravity) > 1.2 || !std::isfinite(norm(c.gravity)))
        throw std::runtime_error("Invalid calibration values");
    c.valid = true;
    return c;
}
void Calibration::save(const std::filesystem::path &p) const {
    std::ostringstream o;
    o << std::setprecision(12);
    if (std::isfinite(gas_v))
        o << gas_v;
    else
        o << "tilt-only";
    o << ' ' << gravity[0] << ' ' << gravity[1] << ' ' << gravity[2] << ' ' << captured_at << '\n';
    Store::atomic(p, o.str());
}
std::optional<bool> Latch::update(double t, std::optional<double> value) {
    // Invalid measurements interrupt dwell, but NEVER clear an existing hazard.
    if (!value || !std::isfinite(*value)) {
        since_.reset();
        return {};
    }
    bool qualifying = active_ ? *value <= low_ : *value >= high_;
    if (!qualifying) {
        since_.reset();
        return {};
    }
    if (!since_)
        since_ = t;
    if (t - *since_ + 1e-9 >= (active_ ? off_ : on_)) {
        active_ = !active_;
        since_.reset();
        return active_;
    }
    return {};
}
Engine::Engine(const Config &c, const Calibration &cal)
    : cfg_(c), cal_(cal), gas_(c.num("gas_high_v", 1.5), c.num("gas_clear_v", 1.2),
                               c.num("gas_confirm_s", 2), c.num("gas_clear_s", 5)),
      shake_(c.num("shaking_high_g", .06), c.num("shaking_clear_g", .03),
             c.num("shaking_confirm_s", 1.5), c.num("shaking_clear_s", 3)),
      tilt_(c.num("tilt_high_deg", 5), c.num("tilt_clear_deg", 3), c.num("tilt_confirm_s", 3),
            c.num("tilt_clear_s", 5)) {}
void Engine::gas(double t, double v) {
    if (!std::isfinite(v) || v < -.01 || v > 3.3)
        throw std::runtime_error("ADC input outside valid range");
    f_.gas_v = std::max(0.0, v);
    f_.gas_response_delta_v = cal_.valid ? v - cal_.gas_v : NAN;
    last_gas_ = t;
}
void Engine::accel(double t, const Vec &v) {
    if (!std::isfinite(norm(v)))
        throw std::runtime_error("Invalid acceleration");
    double dt = last_t_ < 0 ? .01 : std::max(.001, t - last_t_);
    // A long gap invalidates both the RMS window and quiet settling interval.
    if (dt > .1) {
        vibration_.clear();
        quiet_since_ = -1;
        gravity_init_ = false;
    }
    if (!gravity_init_) {
        gravity_ = v;
        gravity_init_ = true;
    }
    double alpha = 1 - std::exp(-dt / 1.0);
    for (int i = 0; i < 3; i++)
        gravity_[i] += alpha * (v[i] - gravity_[i]);
    Vec dyn{};
    for (int i = 0; i < 3; i++)
        dyn[i] = v[i] - gravity_[i];
    double magnitude = norm(dyn);
    vibration_.push_back({t, magnitude * magnitude});
    while (!vibration_.empty() && t - vibration_.front().first > 1.0)
        vibration_.pop_front();
    double sum = 0, peak = 0;
    for (auto x : vibration_) {
        sum += x.second;
        peak = std::max(peak, std::sqrt(x.second));
    }
    bool full = vibration_.size() >= 50 && t - vibration_.front().first >= .8;
    f_.vibration_rms_g = full ? std::sqrt(sum / vibration_.size()) : NAN;
    f_.vibration_peak_g = full ? peak : NAN;
    bool quiet =
        full && f_.vibration_rms_g < cfg_.num("quiet_rms_g", .025) && norm(v) > .9 && norm(v) < 1.1;
    if (!quiet)
        quiet_since_ = -1;
    else if (quiet_since_ < 0)
        quiet_since_ = t;
    f_.tilt_valid =
        cal_.valid && quiet_since_ >= 0 && t - quiet_since_ >= cfg_.num("tilt_settle_s", 3);
    f_.tilt_deg = f_.tilt_valid ? angle(gravity_, cal_.gravity) : NAN;
    f_.ax = v[0];
    f_.ay = v[1];
    f_.az = v[2];
    last_t_ = t;
    last_accel_ = t;
}
std::vector<Transition> Engine::update(double t, bool gok, bool aok, bool ready,
                                       bool demo_warmup_complete) {
    f_.uptime = t;
    f_.gas_ok = gok && last_gas_ >= 0 && t - last_gas_ < 1;
    f_.accel_ok = aok && last_accel_ >= 0 && t - last_accel_ < .2;
    f_.gas_ready = ready && f_.gas_ok;
    f_.gas_demo_mode = cfg_.flag("gas_demo_mode");
    f_.gas_alarm_enabled =
        f_.gas_ok && (f_.gas_ready || (f_.gas_demo_mode && demo_warmup_complete));
    if (!f_.gas_ok) {
        f_.gas_v = NAN;
        f_.gas_response_delta_v = NAN;
    }
    if (!f_.accel_ok) {
        f_.tilt_valid = 0;
        f_.tilt_deg = NAN;
        f_.vibration_rms_g = NAN;
        f_.vibration_peak_g = NAN;
        f_.ax = f_.ay = f_.az = NAN;
    }
    std::vector<Transition> out;
    auto apply = [&](Latch &l, const std::string &name, std::optional<double> v) {
        auto s = l.update(t, v);
        if (s)
            out.push_back({name, *s ? "started" : "cleared", v.value_or(NAN)});
    };
    apply(gas_, "gas_detected",
          f_.gas_alarm_enabled ? std::optional<double>(f_.gas_v) : std::nullopt);
    apply(shake_, "suspected_earthquake",
          f_.accel_ok ? std::optional<double>(f_.vibration_rms_g) : std::nullopt);
    apply(tilt_, "tilt_threshold_exceeded",
          f_.tilt_valid ? std::optional<double>(f_.tilt_deg) : std::nullopt);
    f_.gas_alarm = gas_.active();
    f_.shaking_alarm = shake_.active();
    f_.tilt_alarm = tilt_.active();
    return out;
}
static std::pair<double, double> fit(const std::vector<std::pair<double, double>> &p, size_t n) {
    double mx = 0, my = 0;
    for (size_t i = 0; i < n; i++) {
        mx += p[i].first - p[0].first;
        my += p[i].second;
    }
    mx /= n;
    my /= n;
    double xx = 0, xy = 0;
    for (size_t i = 0; i < n; i++) {
        double x = p[i].first - p[0].first - mx;
        xx += x * x;
        xy += x * (p[i].second - my);
    }
    double b = xx > 1e-9 ? xy / xx : 0;
    return {my - b * mx, b};
}
Forecast forecast(const std::vector<std::pair<double, double>> &input, double horizon, double lo,
                  double hi) {
    Forecast f;
    std::vector<std::pair<double, double>> p;
    for (auto x : input)
        if (std::isfinite(x.first) && std::isfinite(x.second))
            p.push_back(x);
    f.samples = p.size();
    if (!p.empty())
        f.span_s = p.back().first - p.front().first;
    if (p.size() < 30) {
        f.reason = "Need at least 30 valid one-second readings";
        return f;
    }
    if (f.span_s < 30) {
        f.reason = "Need at least 30 seconds of valid history";
        return f;
    }
    for (size_t i = 1; i < p.size(); i++)
        if (p[i].first <= p[i - 1].first || p[i].first - p[i - 1].first > 2.5) {
            f.reason = "History has a sampling gap; collect a contiguous window";
            return f;
        }
    // Rolling-origin validation uses this same forecast horizon, not training error.
    double mae = 0, base = 0;
    size_t n = 0;
    for (size_t i = 20; i < p.size(); i++) {
        auto target =
            std::lower_bound(p.begin() + static_cast<long>(i), p.end(), p[i - 1].first + horizon,
                             [](const auto &x, double t) { return x.first < t; });
        if (target == p.end() || target->first - p[i - 1].first > horizon + 2)
            continue;
        auto ab = fit(p, i);
        double pred = ab.first + ab.second * (target->first - p[0].first);
        pred = std::clamp(pred, lo, hi);
        mae += std::abs(pred - target->second);
        base += std::abs(p[i - 1].second - target->second);
        n++;
    }
    if (n < 5) {
        f.reason = "Need more history for horizon-matched validation";
        return f;
    }
    f.valid = true;
    f.validation_mae = mae / n;
    f.persistence_mae = base / n;
    auto ab = fit(p, p.size());
    f.slope_per_min = ab.second * 60;
    if (f.validation_mae + .000001 < f.persistence_mae * .95) {
        f.method = "linear_trend";
        f.projected = std::clamp(ab.first + ab.second * (f.span_s + horizon), lo, hi);
        f.reason =
            "Trend beat persistence on rolling held-out predictions; provisional extrapolation";
    } else {
        f.method = "persistence";
        f.projected = std::clamp(p.back().second, lo, hi);
        f.reason = "Trend did not beat persistence; hold last observed value";
    }
    return f;
}
std::string frame_json(const Frame &f, const std::string &device) {
    std::ostringstream o;
    o << "{\"schema_version\":1,\"device_id\":" << esc(device)
      << ",\"source\":" << esc(f.simulated ? "simulation" : "hardware") << ",\"seq\":" << f.seq
      << ",\"timestamp\":" << esc(utc(f.timestamp)) << ",\"epoch_s\":" << number(f.timestamp)
      << ",\"uptime_s\":" << number(f.uptime);
    o << ",\"gas_adc_v\":" << number(f.gas_v)
      << ",\"gas_response_delta_v\":" << number(f.gas_response_delta_v)
      << ",\"gas_type\":\"unknown\",\"gas_ppm\":null";
    o << ",\"acceleration_g\":[" << number(f.ax) << ',' << number(f.ay) << ',' << number(f.az)
      << "],\"vibration_rms_g\":" << number(f.vibration_rms_g)
      << ",\"vibration_peak_g\":" << number(f.vibration_peak_g)
      << ",\"tilt_change_deg\":" << number(f.tilt_deg);
    o << ",\"gas_sensor_ok\":" << (f.gas_ok ? "true" : "false")
      << ",\"accelerometer_ok\":" << (f.accel_ok ? "true" : "false")
      << ",\"gas_ready\":" << (f.gas_ready ? "true" : "false")
      << ",\"tilt_valid\":" << (f.tilt_valid ? "true" : "false");
    o << ",\"alarms\":{\"gas\":" << (f.gas_alarm ? "true" : "false")
      << ",\"suspected_earthquake\":" << (f.shaking_alarm ? "true" : "false")
      << ",\"tilt\":" << (f.tilt_alarm ? "true" : "false")
      << "},\"test_active\":" << (f.test_active ? "true" : "false");
    o << ",\"calibration_valid\":" << (f.calibration_valid ? "true" : "false")
      << ",\"mq5_conditioned\":" << (f.mq5_conditioned ? "true" : "false")
      << ",\"storage_ok\":" << (f.storage_ok ? "true" : "false")
      << ",\"outputs_active\":" << (f.outputs_active ? "true" : "false")
      << ",\"gas_demo_mode\":" << (f.gas_demo_mode ? "true" : "false")
      << ",\"gas_alarm_enabled\":" << (f.gas_alarm_enabled ? "true" : "false")
      << ",\"gas_measurement_quality\":"
      << esc(f.gas_demo_mode ? "uncalibrated_demo"
                             : (f.gas_ready ? "conditioned_uncalibrated_voltage" : "not_ready"))
      << '}';
    return o.str();
}
std::string csv_header() {
    return "epoch_s,seq,uptime_s,gas_adc_v,gas_response_delta_v,ax_g,ay_g,az_g,vibration_rms_g,"
           "vibration_peak_g,tilt_change_deg,gas_ok,accel_ok,gas_ready,tilt_valid,gas_alarm,"
           "shaking_alarm,tilt_alarm,test_active,simulated,calibration_valid,mq5_conditioned,"
           "storage_ok,outputs_active,gas_demo_mode,gas_alarm_enabled\n";
}
std::string frame_csv(const Frame &f) {
    std::ostringstream o;
    o << std::setprecision(15) << f.timestamp << ',' << f.seq << ',' << f.uptime << ',' << f.gas_v
      << ',' << f.gas_response_delta_v << ',' << f.ax << ',' << f.ay << ',' << f.az << ','
      << f.vibration_rms_g << ',' << f.vibration_peak_g << ',' << f.tilt_deg << ',' << f.gas_ok
      << ',' << f.accel_ok << ',' << f.gas_ready << ',' << f.tilt_valid << ',' << f.gas_alarm << ','
      << f.shaking_alarm << ',' << f.tilt_alarm << ',' << f.test_active << ',' << f.simulated << ','
      << f.calibration_valid << ',' << f.mq5_conditioned << ',' << f.storage_ok << ','
      << f.outputs_active << ',' << f.gas_demo_mode << ',' << f.gas_alarm_enabled << '\n';
    return o.str();
}
std::optional<Frame> parse_csv(const std::string &line) {
    std::vector<double> v;
    std::istringstream in(line);
    std::string s;
    try {
        while (std::getline(in, s, ',')) {
            s = trim(s);
            size_t end = 0;
            double x = std::stod(s, &end);
            if (end != s.size())
                return {};
            v.push_back(x);
        }
    } catch (...) {
        return {};
    }
    if ((v.size() != 24 && v.size() != 26) || !std::isfinite(v[0]))
        return {};
    if (!std::isfinite(v[1]) || v[1] < 0 || v[1] >= std::pow(2.0, 64) || std::floor(v[1]) != v[1] ||
        !std::isfinite(v[2]) || v[2] < 0)
        return {};
    for (size_t i = 11; i < v.size(); i++)
        if (v[i] != 0 && v[i] != 1)
            return {};
    Frame f;
    f.timestamp = v[0];
    f.seq = static_cast<uint64_t>(v[1]);
    f.uptime = v[2];
    f.gas_v = v[3];
    f.gas_response_delta_v = v[4];
    f.ax = v[5];
    f.ay = v[6];
    f.az = v[7];
    f.vibration_rms_g = v[8];
    f.vibration_peak_g = v[9];
    f.tilt_deg = v[10];
    f.gas_ok = v[11] != 0;
    f.accel_ok = v[12] != 0;
    f.gas_ready = v[13] != 0;
    f.tilt_valid = v[14] != 0;
    f.gas_alarm = v[15] != 0;
    f.shaking_alarm = v[16] != 0;
    f.tilt_alarm = v[17] != 0;
    f.test_active = v[18] != 0;
    f.simulated = v[19] != 0;
    f.calibration_valid = v[20] != 0;
    f.mq5_conditioned = v[21] != 0;
    f.storage_ok = v[22] != 0;
    f.outputs_active = v[23] != 0;
    if (v.size() == 26) {
        f.gas_demo_mode = v[24] != 0;
        f.gas_alarm_enabled = v[25] != 0;
    } else {
        f.gas_alarm_enabled = f.gas_ready;
    }
    return f;
}
Store::Store(std::filesystem::path p) : dir_(std::move(p)) {
    std::filesystem::create_directories(dir_);
}
static void append(const std::filesystem::path &p, const std::string &contents, bool sync) {
    int fd = ::open(p.c_str(), O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0640);
    if (fd < 0)
        throw std::runtime_error("Cannot append " + p.string() + ": " + std::strerror(errno));
    size_t n = 0;
    while (n < contents.size()) {
        auto w = ::write(fd, contents.data() + n, contents.size() - n);
        if (w < 0 && errno == EINTR)
            continue;
        if (w <= 0) {
            ::close(fd);
            throw std::runtime_error("Log write failed");
        }
        n += static_cast<size_t>(w);
    }
    if (sync && ::fdatasync(fd) < 0) {
        ::close(fd);
        throw std::runtime_error("Event sync failed");
    }
    ::close(fd);
}
void Store::atomic(const std::filesystem::path &p, const std::string &s) {
    auto tmp = p.string() + ".tmp." + std::to_string(getpid());
    {
        std::ofstream o(tmp);
        o << s << '\n';
        o.flush();
        if (!o)
            throw std::runtime_error("Cannot write " + tmp);
    }
    std::filesystem::rename(tmp, p);
}
void Store::append_frame(const Frame &f, const std::string &device) {
    // Avoid appending wider v2 rows to a previous version's 24-column CSV.
    auto p = dir_ / ("telemetry-v2-" + utc(f.timestamp).substr(0, 10) + ".csv");
    if (!std::filesystem::exists(p))
        append(p, csv_header(), false);
    append(p, frame_csv(f), false);
    atomic(dir_ / "latest.json", frame_json(f, device));
}
void Store::append_analysis(const std::string &json, double generated_at) {
    append(dir_ / ("forecasts-" + utc(generated_at).substr(0, 10) + ".jsonl"), json + "\n", false);
}
void Store::event(const Frame &f, const std::string &device, const std::string &session,
                  const std::string &type, const std::string &state, double value,
                  const std::string &detail) {
    static uint64_t id = 0;
    std::ostringstream o;
    o << "{\"schema_version\":1,\"event_id\":" << esc(session + "-" + std::to_string(++id))
      << ",\"device_id\":" << esc(device) << ",\"timestamp\":" << esc(utc(f.timestamp))
      << ",\"epoch_s\":" << number(f.timestamp)
      << ",\"source\":" << esc(f.simulated ? "simulation" : "hardware") << ",\"type\":" << esc(type)
      << ",\"state\":" << esc(state) << ",\"value\":" << number(value)
      << ",\"detail\":" << esc(detail)
      << ",\"gas_demo_mode\":" << (f.gas_demo_mode ? "true" : "false")
      << ",\"gas_ready\":" << (f.gas_ready ? "true" : "false")
      << ",\"confirmed_earthquake\":false}";
    append(dir_ / ("events-" + utc(f.timestamp).substr(0, 10) + ".jsonl"), o.str() + "\n", true);
}
} // namespace sp
