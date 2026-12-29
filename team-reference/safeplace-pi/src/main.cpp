#include "safeplace.hpp"
#include <algorithm>
#include <csignal>
#include <cstring>
#include <fcntl.h>
#include <iostream>
#include <memory>
#include <sstream>
#include <stdexcept>
#include <sys/file.h>
#include <sys/ipc.h>
#include <sys/msg.h>
#include <thread>
#include <type_traits>
#include <unistd.h>

namespace {
volatile std::sig_atomic_t running = 1;
void stop(int) {
    running = 0;
}
using namespace sp;
struct Args {
    std::string command, config = "config/safeplace.conf", scenario = "demo";
    bool simulation = false, hardware = false, confirm = false;
    double speed = 1, duration = 0;
    Args(int argc, char **argv) {
        if (argc < 2)
            throw std::runtime_error(
                "Usage: safeplace sensors|analyze|calibrate|calibrate-tilt|status "
                "--simulate|--hardware [--config "
                "FILE] [--scenario demo|normal|gas|shaking|tilt|fault|combined] [--speed 1..50] "
                "[--duration SECONDS] [--confirm-clean-air]");
        command = argv[1];
        for (int i = 2; i < argc; i++) {
            std::string k = argv[i];
            if (k == "--simulate")
                simulation = true;
            else if (k == "--hardware")
                hardware = true;
            else if (k == "--confirm-clean-air")
                confirm = true;
            else if (k == "--config" || k == "--scenario" || k == "--speed" || k == "--duration") {
                if (++i >= argc)
                    throw std::runtime_error("Missing value for " + k);
                std::string v = argv[i];
                if (k == "--config")
                    config = v;
                else if (k == "--scenario")
                    scenario = v;
                else if (k == "--speed")
                    speed = std::stod(v);
                else
                    duration = std::stod(v);
            } else
                throw std::runtime_error("Unknown option: " + k);
        }
        if (simulation == hardware)
            throw std::runtime_error("Choose exactly one of --simulate or --hardware");
        if (!std::isfinite(speed) || speed < 1 || speed > 50 || (!simulation && speed != 1) ||
            !std::isfinite(duration) || duration < 0)
            throw std::runtime_error("Invalid speed/duration; speedup is simulation-only");
        if (command != "sensors" && command != "analyze" && command != "calibrate" &&
            command != "calibrate-tilt" && command != "status")
            throw std::runtime_error("Unknown command");
        if (scenario != "demo" && scenario != "normal" && scenario != "gas" &&
            scenario != "shaking" && scenario != "tilt" && scenario != "fault" &&
            scenario != "combined")
            throw std::runtime_error("Unknown simulation scenario");
    }
};
struct Lock {
    int fd = -1;
    explicit Lock(const std::filesystem::path &p) {
        fd = ::open(p.c_str(), O_CREAT | O_RDWR | O_CLOEXEC, 0640);
        if (fd < 0 || flock(fd, LOCK_EX | LOCK_NB) < 0) {
            if (fd >= 0)
                ::close(fd);
            throw std::runtime_error("Another process owns " + p.string());
        }
    }
    ~Lock() {
        if (fd >= 0)
            ::close(fd);
    }
};
struct MessageQueue {
    int id = -1;
    key_t key;
    bool owner = false;
    // Byte array avoids padding between the SysV long message type and payload,
    // including on a 32-bit userspace. Both peers still need the same build ABI.
    struct Message {
        long type = 1;
        unsigned char data[sizeof(Frame)]{};
    };
    explicit MessageQueue(const std::filesystem::path &p, bool server) : owner(server) {
        {
            std::ofstream file(p, std::ios::app);
            if (!file)
                throw std::runtime_error("Cannot create IPC key file");
        }
        key = ftok(p.c_str(), 'S');
        if (key == -1)
            throw std::runtime_error("Cannot generate IPC queue key");
        id = msgget(key, (server ? IPC_CREAT : 0) | 0600);
        if (server && id < 0)
            throw std::runtime_error("Cannot create SysV message queue: " +
                                     std::string(std::strerror(errno)));
        if (server) {
            Frame ignored;
            while (receive(ignored)) {
            };
        } // discard pre-restart notifications
    }
    bool send(const Frame &f) {
        static_assert(std::is_trivially_copyable<Frame>::value, "IPC frame must be POD-like");
        if (id < 0)
            id = msgget(key, 0600);
        if (id < 0)
            return false;
        Message m;
        std::memcpy(m.data, &f, sizeof(f));
        if (msgsnd(id, &m, sizeof(Frame), IPC_NOWAIT) == 0)
            return true;
        if (errno == EIDRM || errno == EINVAL)
            id = -1;
        return false;
    }
    bool receive(Frame &f) {
        Message m;
        auto n = msgrcv(id, &m, sizeof(Frame), 0, IPC_NOWAIT);
        if (n == sizeof(Frame)) {
            std::memcpy(&f, m.data, sizeof(f));
            return true;
        }
        if (n < 0 && errno != ENOMSG && errno != EINTR)
            throw std::runtime_error("Message queue receive failed: " +
                                     std::string(std::strerror(errno)));
        return false;
    }
    ~MessageQueue() {
        if (owner && id >= 0)
            msgctl(id, IPC_RMID, nullptr);
    }
};
double steady() {
    return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch())
        .count();
}
Calibration simulated_cal() {
    Calibration c;
    c.valid = true;
    c.gas_v = .4;
    c.gravity = {0, 0, 1};
    c.captured_at = utc(now());
    return c;
}
struct Sim {
    double gas = .4;
    Vec accel{0, 0, 1};
    bool gas_ok = true, accel_ok = true, button = false;
};
Sim simulate(double t, const std::string &scenario) {
    Sim s;
    double tilt = 0;
    bool shaking = false;
    if (scenario == "demo") {
        // One deterministic run: normal, gas excursion, shaking, tilt, sensor fault, test.
        if (t >= 12 && t < 24)
            s.gas = .4 + (t - 12) * .15;
        else if (t >= 24 && t < 32)
            s.gas = 2.2;
        else if (t >= 32 && t < 44)
            s.gas = std::max(.4, 2.2 - (t - 32) * .18);
        shaking = t >= 50 && t < 58;
        if (t >= 70 && t < 80)
            tilt = (t - 70) * .8;
        else if (t >= 80 && t < 95)
            tilt = 8;
        s.accel_ok = !(t >= 110 && t < 115);
        s.gas_ok = !(t >= 110 && t < 115);
        s.button = t >= 120 && t < 122;
    } else if (scenario == "gas")
        s.gas = t < 5 ? .4 : 2.0;
    else if (scenario == "shaking")
        shaking = t >= 5;
    else if (scenario == "tilt")
        tilt = t < 5 ? 0 : 8;
    else if (scenario == "fault")
        s.accel_ok = s.gas_ok = t < 5;
    else if (scenario == "combined") {
        s.gas = t < 5 ? .4 : 2;
        tilt = t < 5 ? 0 : 8;
        shaking = t >= 20 && t < 25;
    }
    double r = tilt * std::acos(-1.0) / 180;
    s.accel = {std::sin(r), 0, std::cos(r)};
    if (shaking) {
        s.accel[0] += .18 * std::sin(2 * std::acos(-1.0) * 7 * t);
        s.accel[1] += .12 * std::sin(2 * std::acos(-1.0) * 11 * t);
    }
    // Small repeatable noise, never random nondeterminism in tests.
    s.accel[2] += .001 * std::sin(t * 23);
    s.gas += .001 * std::sin(t);
    return s;
}
int sensors(const Args &a, const Config &c, const std::filesystem::path &dir) {
    Store store(dir);
    Lock lock(dir / "sensors.lock");
    MessageQueue ipc(dir / "ipc.key", false);
    auto cal = a.simulation ? simulated_cal() : Calibration::load(dir / "calibration.txt");
    Engine engine(c, cal);
    {
        std::ifstream in(dir / "alarm_state.txt");
        int g = 0, s = 0, t = 0;
        if (in >> g >> s >> t)
            engine.restore(g, s, t);
    }
    std::unique_ptr<Gpio> gpio;
    if (a.hardware)
        gpio = std::make_unique<Gpio>(c);
    std::unique_ptr<Sensors> hw;
    double start = steady(), epoch = now(), last_gas_attempt = -1, last_retry = -10,
           last_publish = -1, last_frame = -1;
    double last_good_gas = -10, last_good_accel = -10, test_since = -1, test_until = -1;
    bool test_held = false;
    bool previous_fault = false, previous_ready = false, previous_test = false,
         previous_motion = false;
    bool storage_fault = false, last_output = false;
    uint64_t seq = 0, ipc_ok = 0, ipc_dropped = 0, simulation_step = 0;
    auto session =
        std::to_string(static_cast<long long>(epoch * 1000)) + "-" + std::to_string(getpid());
    Frame f;
    f.simulated = a.simulation;
    f.gas_demo_mode = c.flag("gas_demo_mode");
    f.timestamp = epoch;
    auto event = [&](const std::string &type, const std::string &state, double value,
                     const std::string &detail = "") {
        try {
            store.event(f, c.text("device_id", "safeplace-01"), session, type, state, value,
                        detail);
        } catch (const std::exception &e) {
            storage_fault = true;
            std::cerr << "STORAGE FAULT: " << e.what() << '\n';
        }
    };
    event("system", "started", NAN,
          c.flag("gas_demo_mode") ? "Uncalibrated demonstration: gas voltage threshold enabled "
                                    "after warm-up; no concentration/safety claim"
          : a.simulation
              ? "Simulation: no hardware touched"
              : "Hardware mode: prototype thresholds, no certified hazard identification");
    std::cout << "sensors PID=" << getpid()
              << " mode=" << (a.simulation ? "simulation" : "hardware") << " gas_mode="
              << (c.flag("gas_demo_mode") ? "uncalibrated-demo" : "conditioned-gated")
              << " software=v0.2 data=" << dir << '\n';
    while (running) {
        double real = steady();
        // Synthetic inputs have an exact 100 Hz virtual clock. Host scheduling
        // or log IO may slow playback, but must not discard synthetic samples.
        // Real hardware always uses measured elapsed time; never fill its gaps.
        double t = a.simulation ? static_cast<double>(simulation_step) / 100.0 : real - start;
        if (a.duration > 0 && t >= a.duration)
            break;
        bool button = false;
        if (a.simulation) {
            auto s = simulate(t, a.scenario);
            button = s.button;
            if (s.accel_ok) {
                engine.accel(t, s.accel);
                last_good_accel = t;
            }
            if (t - last_gas_attempt >= .25) {
                last_gas_attempt = t;
                if (s.gas_ok) {
                    engine.gas(t, s.gas);
                    last_good_gas = t;
                }
            }
        } else {
            if (!hw && t - last_retry >= 2) {
                last_retry = t;
                try {
                    hw = std::make_unique<Sensors>(c);
                } catch (const std::exception &e) {
                    std::cerr << e.what() << '\n';
                }
            }
            if (hw) {
                try {
                    auto v = hw->accel();
                    if (v) {
                        engine.accel(t, *v);
                        last_good_accel = t;
                    }
                } catch (const std::exception &e) {
                    if (t - last_good_accel < .3)
                        std::cerr << "Accelerometer: " << e.what() << '\n';
                }
                if (t - last_gas_attempt >= .25) {
                    last_gas_attempt = t;
                    try {
                        auto v = hw->gas();
                        if (v) {
                            engine.gas(t, *v);
                            last_good_gas = t;
                        }
                    } catch (const std::exception &e) {
                        if (t - last_good_gas < 1)
                            std::cerr << "ADC: " << e.what() << '\n';
                    }
                }
            }
            button = gpio->button();
        }
        if (button) {
            if (test_since < 0)
                test_since = t;
            if (!test_held && t - test_since >= .05) {
                test_held = true;
                test_until = t + 2;
            }
        } else {
            test_since = -1;
            test_held = false;
        }
        bool gok = t - last_good_gas < 1, aok = t - last_good_accel < .2;
        bool ready = a.simulation || (c.flag("mq5_conditioned") && t >= c.num("gas_warmup_s", 120));
        auto transitions = engine.update(t, gok, aok, ready, t >= c.num("gas_warmup_s", 120));
        f = engine.frame();
        f.timestamp = epoch + t;
        f.simulated = a.simulation;
        f.test_active = t < test_until;
        f.seq = seq;
        bool hazard = f.gas_alarm || f.shaking_alarm || f.tilt_alarm;
        bool fault = (!gok || !aok) && t > 2;
        // Output action happens BEFORE file IO or IPC. Faults use a separate short chirp.
        bool output =
            hazard || f.test_active || ((fault || storage_fault) && std::fmod(t, 5) < .15);
        f.calibration_valid = cal.valid;
        f.mq5_conditioned = a.simulation || c.flag("mq5_conditioned");
        f.storage_ok = !storage_fault;
        f.outputs_active = output;
        if (gpio && output != last_output) {
            gpio->output(output, output);
            last_output = output;
        }
        for (auto &tr : transitions)
            event(tr.type, tr.state, tr.value,
                  tr.type == "gas_detected" && c.flag("gas_demo_mode")
                      ? "UNCALIBRATED DEMO: measured ADC voltage threshold crossed; not gas "
                        "concentration or certified safety limit"
                  : tr.type == "suspected_earthquake"
                      ? "Local sustained shaking; earthquake origin unconfirmed"
                      : "Demonstration threshold; not a certified safety limit");
        if (!transitions.empty())
            try {
                Store::atomic(dir / "alarm_state.txt", std::to_string(f.gas_alarm) + " " +
                                                           std::to_string(f.shaking_alarm) + " " +
                                                           std::to_string(f.tilt_alarm));
            } catch (const std::exception &e) {
                storage_fault = true;
                std::cerr << e.what() << '\n';
            }
        if (fault != previous_fault) {
            event("sensor_fault", fault ? "started" : "cleared", NAN,
                  "gas_ok=" + std::to_string(gok) + ", accel_ok=" + std::to_string(aok));
            previous_fault = fault;
        }
        if (bool(f.gas_ready) != previous_ready) {
            event("gas_readiness", f.gas_ready ? "ready" : "not_ready", NAN);
            previous_ready = f.gas_ready;
        }
        if (bool(f.test_active) != previous_test) {
            event("alarm_test", f.test_active ? "started" : "cleared", NAN,
                  "Physical button in hardware mode; does not clear hazard alarms");
            previous_test = f.test_active;
        }
        bool motion = f.accel_ok && !f.tilt_valid;
        if (motion != previous_motion && t > 5) {
            event("tilt_quality", motion ? "unavailable" : "valid", NAN,
                  cal.valid ? "Tilt requires stable gravity and quiet settling"
                            : "Installation calibration is missing");
            previous_motion = motion;
        }
        if (t - last_frame >= 1) {
            last_frame = t;
            f.seq = ++seq;
            try {
                store.append_frame(f, c.text("device_id", "safeplace-01"));
                if (storage_fault) {
                    event("storage_fault", "cleared", NAN);
                    storage_fault = false;
                }
            } catch (const std::exception &e) {
                storage_fault = true;
                std::cerr << "STORAGE FAULT: " << e.what() << '\n';
            }
            if (ipc.send(f))
                ipc_ok++;
            else
                ipc_dropped++;
        }
        if (t - last_publish >= 5) {
            last_publish = t;
            std::cout << frame_json(f, c.text("device_id", "safeplace-01"))
                      << " ipc_sent=" << ipc_ok << " ipc_unavailable=" << ipc_dropped << '\n';
        }
        // Pace virtual playback against wall time without skipping virtual ticks.
        if (a.simulation) {
            ++simulation_step;
            auto target = start + static_cast<double>(simulation_step) / 100.0 / a.speed;
            std::this_thread::sleep_until(std::chrono::steady_clock::time_point(
                std::chrono::duration_cast<std::chrono::steady_clock::duration>(
                    std::chrono::duration<double>(target))));
        } else
            std::this_thread::sleep_for(std::chrono::milliseconds(2));
    }
    event("system", "stopped", NAN,
          "Outputs are released on clean shutdown; latched alarm state remains on disk");
    return 0;
}
class Tailer {
    std::map<std::filesystem::path, std::streamoff> offsets_;

  public:
    std::vector<Frame> read(const std::filesystem::path &dir) {
        std::vector<std::filesystem::path> paths;
        for (auto &p : std::filesystem::directory_iterator(dir)) {
            auto name = p.path().filename().string();
            if (name.rfind("telemetry-", 0) == 0 && p.path().extension() == ".csv")
                paths.push_back(p.path());
        }
        std::sort(paths.begin(), paths.end());
        if (paths.size() > 2)
            paths.erase(paths.begin(), paths.end() - 2);
        std::vector<Frame> out;
        for (auto &p : paths) {
            std::ifstream in(p);
            auto &offset = offsets_[p];
            if (std::filesystem::file_size(p) < static_cast<uintmax_t>(offset))
                offset = 0;
            in.seekg(offset);
            std::string line;
            while (in) {
                auto before = in.tellg();
                if (!std::getline(in, line) || in.eof()) {
                    offset = before;
                    break;
                }
                offset = in.tellg();
                auto f = parse_csv(line);
                if (f)
                    out.push_back(*f);
            }
        }
        return out;
    }
};
std::string forecast_json(const Forecast &f, double horizon) {
    return "{\"available\":" + std::string(f.valid ? "true" : "false") +
           ",\"method\":" + esc(f.method) + ",\"horizon_s\":" + number(horizon) +
           ",\"projected_value\":" + number(f.projected) +
           ",\"slope_per_minute\":" + number(f.slope_per_min) +
           ",\"validation_mae\":" + number(f.validation_mae) +
           ",\"persistence_mae\":" + number(f.persistence_mae) +
           ",\"samples\":" + std::to_string(f.samples) + ",\"history_span_s\":" + number(f.span_s) +
           ",\"reason\":" + esc(f.reason) + "}";
}
int analyze(const Args &a, const Config &c, const std::filesystem::path &dir) {
    Store store(dir);
    Lock lock(dir / "analysis.lock");
    MessageQueue ipc(dir / "ipc.key", true);
    Tailer tail;
    std::deque<Frame> history;
    double last_rx = -100, last_write = -100, last_archive = -100, start = steady();
    uint64_t received = 0;
    auto ingest = [&](const Frame &f) {
        if (f.simulated != a.simulation)
            return;
        if (!history.empty() &&
            (f.timestamp <= history.back().timestamp || f.uptime < history.back().uptime)) {
            history.clear();
        }
        history.push_back(f);
        while (history.size() > 180 ||
               (!history.empty() && f.timestamp - history.front().timestamp > 120))
            history.pop_front();
    };
    // Replay stored history after a restart; it remains stale until live data arrives.
    for (auto &f : tail.read(dir))
        ingest(f);
    std::cout << "analyze PID=" << getpid() << " IPC=SysV-message-queue id=" << ipc.id << '\n';
    while (running) {
        if (a.duration > 0 && steady() - start >= a.duration)
            break;
        Frame message;
        while (ipc.receive(message)) {
            if (message.magic == 0x53504631 && message.version == 2 &&
                message.simulated == a.simulation) {
                received++;
                last_rx = steady();
            }
        }
        // Queue messages notify; durable CSV is the replay authority. A full/missing
        // queue cannot lose recorded events/history. Periodically replay new rows.
        auto frames = tail.read(dir);
        for (auto &f : frames)
            ingest(f);
        if (!frames.empty())
            last_rx = steady();
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
        double real = steady();
        if (real - last_write < 1)
            continue;
        last_write = real;
        bool stale = history.empty() || real - last_rx > 3;
        std::vector<std::pair<double, double>> gas, tilt;
        std::vector<double> vibration;
        if (!history.empty())
            for (auto &f : history) {
                // Invalid intervals break contiguous forecast windows instead of bridging gaps.
                if ((f.gas_ready || (f.gas_demo_mode && f.gas_alarm_enabled)) && f.gas_ok &&
                    std::isfinite(f.gas_v))
                    gas.push_back({f.timestamp, f.gas_v});
                else
                    gas.clear();
                if (f.tilt_valid && f.accel_ok && std::isfinite(f.tilt_deg))
                    tilt.push_back({f.timestamp, f.tilt_deg});
                else
                    tilt.clear();
                if (f.timestamp >= history.back().timestamp - 60 && f.accel_ok &&
                    std::isfinite(f.vibration_rms_g))
                    vibration.push_back(f.vibration_rms_g);
            }
        double h = c.num("forecast_horizon_s", 30);
        auto gf = forecast(gas, h, 0, 3.3), tf = forecast(tilt, h, 0, 180);
        if (stale) {
            gf.valid = tf.valid = false;
            gf.projected = tf.projected = NAN;
            gf.reason = tf.reason = "Live sensing is stale";
        }
        double median = NAN, peak = NAN;
        if (!vibration.empty()) {
            std::sort(vibration.begin(), vibration.end());
            size_t n = vibration.size();
            median = n % 2 ? vibration[n / 2] : (vibration[n / 2 - 1] + vibration[n / 2]) / 2;
            peak = vibration.back();
        }
        std::ostringstream o;
        o << "{\"schema_version\":1,\"device_id\":" << esc(c.text("device_id", "safeplace-01"))
          << ",\"source\":" << esc(a.simulation ? "simulation" : "hardware")
          << ",\"gas_demo_mode\":" << (c.flag("gas_demo_mode") ? "true" : "false")
          << ",\"generated_at\":" << esc(utc(now()))
          << ",\"source_stale\":" << (stale ? "true" : "false") << ",\"last_sample_at\":"
          << (history.empty() ? "null" : esc(utc(history.back().timestamp)))
          << ",\"projection_target_at\":"
          << (history.empty() ? "null" : esc(utc(history.back().timestamp + h)))
          << ",\"ipc_messages_received\":" << received
          << ",\"gas_adc_v_forecast\":" << forecast_json(gf, h)
          << ",\"tilt_change_deg_forecast\":" << forecast_json(tf, h)
          << ",\"vibration_last_60s\":{\"median_rms_g\":" << number(median)
          << ",\"max_rms_g\":" << number(peak) << ",\"valid_samples\":" << vibration.size()
          << "},\"earthquake_probability\":null,\"collapse_probability\":null,\"note\":\"Trends "
             "are provisional; alarms use measured values only\"}";
        Store::atomic(dir / "latest_analysis.json", o.str());
        if (real - last_archive >= 5) {
            store.append_analysis(o.str(), now());
            last_archive = real;
        }
    }
    return 0;
}
int calibrate_tilt(const Args &a, const Config &c, const std::filesystem::path &dir) {
    Store store(dir);
    Lock lock(dir / "sensors.lock");
    auto cal = Calibration::load(dir / "calibration.txt");
    if (a.simulation) {
        cal.valid = true;
        cal.gravity = {0, 0, 1};
        cal.captured_at = utc(now());
        cal.save(dir / "calibration.txt");
        std::cout << "Simulation tilt reference saved; no hardware touched\n";
        return 0;
    }
    Sensors hw(c);
    std::vector<Vec> vectors;
    double begin = steady(), last_sample = begin, max_gap = 0;
    std::cout << "Collecting a 10-second installation tilt reference. Keep the mounted "
                 "ADXL345 stationary; gas conditioning is not required.\n";
    while (running && steady() - begin < 10) {
        auto v = hw.accel();
        if (v) {
            double t = steady();
            max_gap = std::max(max_gap, t - last_sample);
            last_sample = t;
            vectors.push_back(*v);
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(2));
    }
    max_gap = std::max(max_gap, steady() - last_sample);
    if (!running || vectors.size() < 400 || max_gap > .2)
        throw std::runtime_error(
            "Tilt calibration rejected: insufficient continuous acceleration samples");
    Vec mean{0, 0, 0};
    for (auto v : vectors)
        for (int i = 0; i < 3; ++i)
            mean[i] += v[i] / vectors.size();
    double noise = 0;
    for (auto v : vectors) {
        Vec residual{};
        for (int i = 0; i < 3; ++i)
            residual[i] = v[i] - mean[i];
        noise += norm(residual) * norm(residual);
    }
    noise = std::sqrt(noise / vectors.size());
    if (noise > .02 || norm(mean) < .9 || norm(mean) > 1.1)
        throw std::runtime_error(
            "Tilt calibration rejected: movement/noise or implausible gravity");
    cal.valid = true;
    cal.gravity = mean;
    cal.captured_at = utc(now());
    // An existing gas baseline is preserved. Otherwise it remains unknown (NaN).
    cal.save(dir / "calibration.txt");
    std::cout << "Saved tilt installation reference; noise=" << noise
              << " g. Gas conditioning and gas calibration were not changed.\n";
    return 0;
}
int calibrate(const Args &a, const Config &c, const std::filesystem::path &dir) {
    Store store(dir);
    Lock lock(dir / "sensors.lock");
    if (a.simulation) {
        simulated_cal().save(dir / "calibration.txt");
        std::cout << "Simulation calibration saved; no GPIO/I2C used\n";
        return 0;
    }
    if (!a.confirm)
        throw std::runtime_error("Calibration requires --confirm-clean-air after conditioning, "
                                 "warm-up and mounting in the intended reference position");
    if (!c.flag("mq5_conditioned"))
        throw std::runtime_error(
            "Complete MQ-5 initial conditioning, then set mq5_conditioned=true");
    Sensors hw(c);
    std::vector<Vec> vectors;
    std::vector<double> gases;
    double begin = steady(), lastgas = -1;
    std::cout << "Waiting " << c.num("gas_warmup_s", 120)
              << " seconds for warm-up, then collecting 10 seconds. Keep the sensor fixed in its "
                 "installation reference position.\n";
    while (running) {
        double t = steady() - begin;
        auto v = hw.accel();
        if (v && t >= c.num("gas_warmup_s", 120))
            vectors.push_back(*v);
        if (t - lastgas >= .25) {
            lastgas = t;
            auto g = hw.gas();
            if (g && t >= c.num("gas_warmup_s", 120))
                gases.push_back(*g);
        }
        if (t >= c.num("gas_warmup_s", 120) + 10)
            break;
        std::this_thread::sleep_for(std::chrono::milliseconds(2));
    }
    if (!running || vectors.size() < 500 || gases.size() < 30)
        throw std::runtime_error("Not enough valid calibration samples");
    Calibration cal;
    Vec sum{0, 0, 0};
    for (auto v : vectors)
        for (int i = 0; i < 3; i++)
            sum[i] += v[i];
    for (int i = 0; i < 3; i++)
        sum[i] /= vectors.size();
    double noise = 0;
    for (auto v : vectors) {
        Vec d{};
        for (int i = 0; i < 3; i++)
            d[i] = v[i] - sum[i];
        noise += norm(d) * norm(d);
    }
    noise = std::sqrt(noise / vectors.size());
    auto range = std::minmax_element(gases.begin(), gases.end());
    double mean = 0;
    for (double g : gases)
        mean += g;
    mean /= gases.size();
    if (noise > .02 || norm(sum) < .9 || norm(sum) > 1.1 || *range.second - *range.first > .05 ||
        mean >= c.num("gas_clear_v", 1.2) || mean < 0)
        throw std::runtime_error("Calibration rejected: motion, invalid gravity, unstable gas or "
                                 "baseline above clear threshold");
    cal.valid = true;
    cal.gravity = sum;
    cal.gas_v = mean;
    cal.captured_at = utc(now());
    cal.save(dir / "calibration.txt");
    std::cout << "Saved installation reference; gas baseline=" << mean
              << " ADC volts, acceleration noise=" << noise << " g. This is not ppm calibration.\n";
    return 0;
}
} // namespace
int main(int argc, char **argv) {
    try {
        std::signal(SIGINT, stop);
        std::signal(SIGTERM, stop);
        Args a(argc, argv);
        Config c(a.config);
        auto dir = std::filesystem::absolute(c.text("data_dir", "./data")) /
                   (a.simulation ? "simulation" : "hardware");
        if (a.command == "sensors")
            return sensors(a, c, dir);
        if (a.command == "analyze")
            return analyze(a, c, dir);
        if (a.command == "calibrate")
            return calibrate(a, c, dir);
        if (a.command == "calibrate-tilt")
            return calibrate_tilt(a, c, dir);
        for (auto name : {"latest.json", "latest_analysis.json"}) {
            std::ifstream in(dir / name);
            std::cout << name << ":\n";
            if (in)
                std::cout << in.rdbuf();
            else
                std::cout << "No data yet\n";
        }
        return 0;
    } catch (const std::exception &e) {
        std::cerr << "safeplace: " << e.what() << '\n';
        return 1;
    }
}
