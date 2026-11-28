#!/bin/sh
# Surface Heat Diffuse Skinning (Mingfen Wang, MIT - shd/LICENSE; github.com/meshonline/Surface-Heat-Diffuse-Skinning)
# built as a command-line tool for Rig > Bind > Voxel Heat (0.24.366).  Linux x64 (g++), Windows x64 (MinGW-w64 g++,
# static: no extra DLLs).  Output: addon/mecha_lab/bin/
set -e
cd "$(dirname "$0")/shd"
OUT=../../../addon/mecha_lab/bin
g++ *.cpp -static-libgcc -static-libstdc++ -std=c++11 -pthread -O2 -o "$OUT/shd_linux_x64"
x86_64-w64-mingw32-g++ *.cpp -static -static-libgcc -static-libstdc++ -std=c++11 -O2 -s -o "$OUT/shd_win_x64.exe" -lpthread
ls -l "$OUT"/shd_*
