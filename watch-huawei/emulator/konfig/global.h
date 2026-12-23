// Ersatz fuer resource_management_lite: Sprache und Region der Uhr (--sprache).
#pragma once
#include <cstdint>
#define MAX_LANGUAGE_LENGTH 4
#define MAX_REGION_LENGTH 4
extern "C" {
void GLOBAL_ConfigLanguage(const char *sprache);
int32_t GLOBAL_GetLanguage(char *ziel, uint8_t len);
int32_t GLOBAL_GetRegion(char *ziel, uint8_t len);
}
