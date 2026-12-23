// console.* der App: die Engine gibt zeichenweise per printf aus -> gesammelt als Zeile mit virtueller Zeit (plattform.cpp)
#pragma once
#include <cstdio>
#include <cstring>
int pfAusgabe(const char *format, ...);
#define printf pfAusgabe
