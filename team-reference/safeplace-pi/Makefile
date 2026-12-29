CXX ?= g++
CPPFLAGS += -Isrc
CXXFLAGS ?= -O2 -g
CXXFLAGS += -std=c++17 -Wall -Wextra -Wpedantic -pthread
SOURCES = src/main.cpp src/core.cpp src/hardware.cpp

all: build/safeplace
build/safeplace: $(SOURCES) src/safeplace.hpp
	mkdir -p build
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) $(SOURCES) -o $@
build/core_tests: tests/core_tests.cpp src/core.cpp src/safeplace.hpp
	mkdir -p build
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) tests/core_tests.cpp src/core.cpp -o $@
test: all build/core_tests
	./build/core_tests
	bash tests/integration.sh
	bash tests/simulation_timing.sh
	bash tests/demo_mode.sh
clean:
	rm -rf build
.PHONY: all test clean
