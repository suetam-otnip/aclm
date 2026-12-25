
NDK  ?= /opt/android-ndk
API  ?= 35
ARCH := aarch64
HOST := linux-x86_64

TOOLCHAIN := $(NDK)/toolchains/llvm/prebuilt/$(HOST)
CXX       := $(TOOLCHAIN)/bin/$(ARCH)-linux-android$(API)-clang++

TARGET := accelerometer
SRC    := main.cpp

CXXFLAGS := -std=c++17 -O2 -Wall -Wextra
LDFLAGS  := -static-libstdc++
LDLIBS   := -landroid

.PHONY: all clean

all: $(TARGET)

$(TARGET): $(SRC) Makefile
	$(CXX) $(CXXFLAGS) $(SRC) $(LDFLAGS) $(LDLIBS) -o $@

clean:
	rm -f $(TARGET)
