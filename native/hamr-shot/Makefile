# Build locally with the system toolchain. No dependency download or install.
build/hamr-shot: main.cpp $(wildcard *.hpp) Makefile
	mkdir -p build
	$(CXX) $(CPPFLAGS) -std=c++17 -O2 -ffp-contract=off -Wall -Wextra -Wpedantic $(CXXFLAGS) main.cpp $(LDFLAGS) -o $@
