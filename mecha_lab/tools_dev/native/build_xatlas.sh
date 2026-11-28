#!/bin/sh
# xatlas (Jonathan Young, MIT - xatlas/LICENSE; github.com/jpcy/xatlas) + our C call (mxatlas.cpp) for the bake UVs
# (0.24.366).  Linux x64 (g++), Windows x64 (MinGW-w64, static: no extra DLLs).  Output: addon/mecha_lab/bin/
set -e
cd "$(dirname "$0")/xatlas"
OUT=../../../addon/mecha_lab/bin
g++ -O2 -DNDEBUG -std=c++11 -fPIC -shared -pthread -static-libgcc -static-libstdc++ -fvisibility=hidden -s mxatlas.cpp xatlas.cpp -o "$OUT/mxatlas_linux_x64.so"
x86_64-w64-mingw32-g++-posix -O2 -DNDEBUG -std=c++11 -shared -static -static-libgcc -static-libstdc++ -s mxatlas.cpp xatlas.cpp -o "$OUT/mxatlas_win_x64.dll" -lpthread
ls -l "$OUT"/mxatlas_*
