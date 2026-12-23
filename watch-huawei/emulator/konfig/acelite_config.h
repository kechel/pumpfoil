// Einstellungen der Engine fuer den Emulator: die des offenen Simulators, aber Zeitgeber wie auf der Uhr ueber die
// Nachrichtenschlange und die Systemmodule aus src/module.cpp (als Produktmodule) statt der eingebauten.
#ifndef PF_ACELITE_CONFIG_H
#define PF_ACELITE_CONFIG_H
#include_next "acelite_config.h"
#undef SYNC_TIMER_CALLBACK
#undef FEATURE_MODULE_DEVICE
#undef FEATURE_MODULE_GEO
#undef FEATURE_MODULE_SENSOR
#undef FEATURE_MODULE_BRIGHTNESS
#undef FEATURE_MODULE_BATTERY
#undef FEATURE_MODULE_CONFIGURATION
#undef FEATURE_MODULE_STORAGE
#undef ENABLE_MODULE_REQUIRE_TEST
#undef FEATURE_PRODUCT_MODULE
#undef FEATURE_FEATURE_ABILITY_MODULE
#define FEATURE_FEATURE_ABILITY_MODULE 0
#define FEATURE_PRODUCT_MODULE 1
#endif
