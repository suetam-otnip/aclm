#include <filesystem>
#include <android/sensor.h>
#include <android/looper.h>

#include <csignal>
#include <cstdio>
#include <cstdint>
#include <unistd.h>
#include <ctime>
#include <cerrno>
#include <string>
#include <fcntl.h>
#include <cstdlib>
#include <cmath>
#include <deque>

// Signal-safe stop flag.
volatile sig_atomic_t running = 1;

// Called when Ctrl+C sends SIGINT.
void stopHandler(int) {
    running = 0;
}

// All trim durations are specified in seconds and converted to nanoseconds.
bool parseTrim(const char* value, int64_t& durationNs) {
    char* end = nullptr;
    errno = 0;
    const double seconds = std::strtod(value, &end);
    // Upper bound also avoids overflowing int64_t during conversion.
    if (end == value || *end != '\0' || errno == ERANGE ||
        !std::isfinite(seconds) || seconds < 0.0 || seconds > 1e9) {
        return false;
    }
    durationNs = static_cast<int64_t>(std::llround(seconds * 1e9));
    return true;
}

void printUsage(const char* program) {
    fprintf(stderr,
            "Usage: %s [--start-trim SECONDS] [--end-trim SECONDS]\n"
            "Defaults: --start-trim 10 --end-trim 5\n"
            "Set either value to 0 to disable that trim.\n", program);
}

struct Sample {
    int64_t timestamp;
    float x, y, z;
};

int main(int argc, char* argv[]) {
    constexpr int SAMPLE_PERIOD_US = 5000; // 50 Hz
    constexpr int SENSOR_ID = 1;

    int64_t startTrimNs = 10'000'000'000LL;
    int64_t endTrimNs = 5'000'000'000LL;

    for (int i = 1; i < argc; ++i) {
        const std::string option = argv[i];
        if (option == "--help" || option == "-h") {
            printUsage(argv[0]);
            return 0;
        }

        int64_t* trim = nullptr;
        if (option == "--start-trim")
            trim = &startTrimNs;
        else if (option == "--end-trim")
            trim = &endTrimNs;

        if (!trim || i + 1 >= argc || !parseTrim(argv[++i], *trim)) {
            fprintf(stderr, "Invalid option or trim duration: %s\n",
                    option.c_str());
            printUsage(argv[0]);
            return 1;
        }
    }

    // Capture Ctrl+C and termination requests.
    std::signal(SIGINT, stopHandler);
    std::signal(SIGTERM, stopHandler);


    namespace fs = std::filesystem;
    std::error_code ec;

    // Obtain the actual executable path.
    fs::path executable = fs::read_symlink("/proc/self/exe", ec);

    if (ec) {
        fprintf(stderr, "Cannot determine executable path: %s\n",
                ec.message().c_str());
        return 1;
    }

    // Create data/ alongside the executable.
    fs::path dataDir = executable.parent_path() / "data";

    fs::create_directories(dataDir, ec);

    if (ec) {
        fprintf(stderr, "Cannot create data directory: %s\n",
                ec.message().c_str());
        return 1;
    }

    // ----------------------------------------
    // Generate a unique CSV filename
    // ----------------------------------------

    std::time_t now = std::time(nullptr);
    std::tm localTime{};

    if (localtime_r(&now, &localTime) == nullptr) {
        fprintf(stderr, "Cannot obtain local time\n");
        return 1;
    }

    char timestamp[32];

    if (std::strftime(
            timestamp,
            sizeof(timestamp),
            "%Y%m%d_%H%M%S",
            &localTime) == 0) {
        fprintf(stderr, "Cannot format timestamp\n");
        return 1;
    }

    std::string filename;
    FILE* file = nullptr;

    for (int i = 0; i < 10000; ++i) {
        filename = "suspension_";
        filename += timestamp;

        // Avoid overwriting existing recordings.
        if (i > 0) {
            filename += "_";
            filename += std::to_string(i);
        }

        filename += ".csv";
        filename = (dataDir / filename).string();

        // O_EXCL ensures the file does not
        // already exist.
        int fd = open(
            filename.c_str(),
            O_WRONLY | O_CREAT | O_EXCL,
            0644
        );

        if (fd >= 0) {
            file = fdopen(fd, "w");

            if (!file) {
                perror("fdopen failed");
                close(fd);
                unlink(filename.c_str());
                return 1;
            }

            break;
        }

        if (errno != EEXIST) {
            perror("Cannot create CSV");
            return 1;
        }
    }

    if (!file) {
        fprintf(stderr,
                "Could not generate a unique filename\n");
        return 1;
    }

    // CSV header.
    fprintf(file, "timestamp_ns,x,y,z\n");

    // ----------------------------------------
    // Initialize Android sensor manager
    // ----------------------------------------

    ASensorManager* manager =
        ASensorManager_getInstance();

    if (!manager) {
        fprintf(stderr, "Sensor manager unavailable\n");
        fclose(file);
        return 1;
    }

    const ASensor* sensor =
        ASensorManager_getDefaultSensor(
            manager,
            ASENSOR_TYPE_ACCELEROMETER);

    if (!sensor) {
        fprintf(stderr, "Accelerometer unavailable\n");
        fclose(file);
        return 1;
    }

    // Prepare event loop.
    ALooper* looper =
        ALooper_prepare(
            ALOOPER_PREPARE_ALLOW_NON_CALLBACKS);

    if (!looper) {
        fprintf(stderr, "Cannot prepare looper\n");
        fclose(file);
        return 1;
    }

    ASensorEventQueue* queue =
        ASensorManager_createEventQueue(
            manager,
            looper,
            SENSOR_ID,
            nullptr,
            nullptr);

    if (!queue) {
        fprintf(stderr, "Cannot create event queue\n");
        fclose(file);
        return 1;
    }

    // Start sampling at approximately 50 Hz.
    int status =
        ASensorEventQueue_registerSensor(
            queue, sensor, SAMPLE_PERIOD_US, 0);

    if (status < 0) {
        fprintf(stderr,
                "Cannot enable sensor: %d\n", status);

        ASensorManager_destroyEventQueue(
            manager, queue);

        fclose(file);
        return 1;
    }

    fprintf(stderr, "Sensor: %s\n",
            ASensor_getName(sensor));

    fprintf(stderr, "Recording to: %s\n",
            filename.c_str());

    fprintf(stderr, "Trimming: %.3f s at start, %.3f s at end\n",
            startTrimNs / 1e9, endTrimNs / 1e9);
    fprintf(stderr, "Press Ctrl+C to stop.\n");

    // ----------------------------------------
    // Recording loop
    // ----------------------------------------

    uint64_t samples = 0; // Samples actually written to CSV.
    uint64_t received = 0;
    uint64_t trimmedStart = 0;
    int64_t recordingStart = -1;

    // Retain only the trailing end-trim window in memory.
    std::deque<Sample> pending;
    int64_t firstTimestamp = -1;
    int64_t lastTimestamp = -1;
    bool error = false;

    while (running) {
        // Timeout allows checking the stop flag.
        int id = ALooper_pollOnce(
            250, nullptr, nullptr, nullptr);

        if (!running)
            break;

        if (id == ALOOPER_POLL_ERROR) {
            fprintf(stderr, "Looper error\n");
            error = true;
            break;
        }

        if (id != SENSOR_ID)
            continue;

        // Fixed-size buffer.
        ASensorEvent events[32];

        ssize_t count = 0;

        while (running &&
               (count = ASensorEventQueue_getEvents(
                    queue, events, 32)) > 0) {

            for (ssize_t i = 0; i < count; ++i) {
                if (!running)
                    break;

                const ASensorEvent& e = events[i];

                if (e.type != ASENSOR_TYPE_ACCELEROMETER)
                    continue;

                ++received;
                if (recordingStart < 0)
                    recordingStart = e.timestamp;

                // Ignore samples in the initial trim interval.
                if (e.timestamp - recordingStart < startTrimNs) {
                    ++trimmedStart;
                    continue;
                }

                pending.push_back({e.timestamp, e.acceleration.x,
                                   e.acceleration.y, e.acceleration.z});

                // A sample is safe to write once it is at least endTrimNs
                // older than the newest sample. No sampling-rate assumption.
                while (!pending.empty() &&
                       e.timestamp - pending.front().timestamp >= endTrimNs) {
                    const Sample& s = pending.front();

                    if (fprintf(file, "%lld,%.6f,%.6f,%.6f\n",
                                (long long)s.timestamp, s.x, s.y, s.z) < 0) {
                        perror("Error writing CSV");
                        error = true;
                        running = 0;
                        break;
                    }

                    if (firstTimestamp < 0)
                        firstTimestamp = s.timestamp;
                    lastTimestamp = s.timestamp;
                    ++samples;
                    pending.pop_front();

                    if (samples % 100 == 0 && fflush(file) != 0) {
                        perror("Error flushing CSV");
                        error = true;
                        running = 0;
                        break;
                    }
                }
            }
        }

        if (count < 0) {
            fprintf(stderr, "Sensor read error\n");
            error = true;
            break;
        }
    }

    // ----------------------------------------
    // Stop recording and release resources
    // ----------------------------------------

    ASensorEventQueue_disableSensor(
        queue, sensor);

    ASensorManager_destroyEventQueue(
        manager, queue);

    // Discard the pending tail rather than writing it to disk.
    // If the recording is shorter than both trims combined, the CSV
    // will contain only its header.
    const std::size_t trimmedEnd = pending.size();
    pending.clear();

    // Close the CSV, flushing remaining data.
    if (fclose(file) != 0) {
        perror("Error closing CSV");
        error = true;
    }

    double duration = 0.0;

    if (samples > 1) {
        duration = (lastTimestamp - firstTimestamp)
                   / 1e9;
    }

    fprintf(stderr, "\nRecording finished.\n");

    fprintf(stderr, "Received samples: %llu\n",
            (unsigned long long)received);
    fprintf(stderr, "Discarded at start: %llu\n",
            (unsigned long long)trimmedStart);
    fprintf(stderr, "%s at end: %zu\n",
            error ? "Unwritten buffered samples" : "Discarded", trimmedEnd);

    if (samples == 0 && !error) {
        fprintf(stderr, "No samples remain after trimming.\n");
    }

    fprintf(stderr, "Saved samples: %llu\n",
            (unsigned long long)samples);

    fprintf(stderr, "Duration: %.2f seconds\n",
            duration);

    fprintf(stderr, "File: %s\n",
            filename.c_str());

    if (duration > 0.0) {
        fprintf(stderr, "Average rate: %.2f Hz\n",
                (samples - 1) / duration);
    }

    return error ? 1 : 0;
}
