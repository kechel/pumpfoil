cmake_minimum_required(VERSION 3.16)
project(lite_emu C CXX)
set(CMAKE_CXX_STANDARD 17)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE RelWithDebInfo)
endif()
add_compile_options(-m${BITS} -w -fpermissive)
add_link_options(-m${BITS})
if(BITS EQUAL 32)
  add_compile_options(-msse2 -mfpmath=sse)
endif()
set(ACE ${Q}/arkui_ace_engine_lite)
set(UI ${Q}/arkui_ui_lite)
set(GU ${Q}/graphic_graphic_utils_lite)
set(JR ${Q}/third_party_jerryscript)
set(FT ${Q}/third_party_freetype/freetype-2.13.3)
set(UT ${Q}/commonlibrary_utils_lite)
set(SEC ${Q}/third_party_bounds_checking_function)

# --- JerryScript: Schalter wie der Simulator-Bau (BUILD.gn, engine.gni), 16-Bit-Zeiger wie die Uhr
file(GLOB_RECURSE JERRY ${JR}/jerry-core/*.c ${JR}/jerry-ext/*.c)
add_library(jerry STATIC ${JERRY} ${JR}/jerry-port/default/default-external-context.c ${JR}/jerry-port/default/default-io.c
  ${JR}/jerry-port/default/default-fatal.c ${JR}/jerry-port/default/default-debugger.c ${JR}/jerry-port/default/default-module.c)
set(JERRY_INC ${JR}/jerry-core ${JR}/jerry-core/include ${JR}/jerry-core/api ${JR}/jerry-core/debugger ${JR}/jerry-core/ecma/base
  ${JR}/jerry-core/ecma/builtin-objects ${JR}/jerry-core/ecma/builtin-objects/typedarray ${JR}/jerry-core/ecma/operations
  ${JR}/jerry-core/ext ${JR}/jerry-core/jcontext ${JR}/jerry-core/jmem ${JR}/jerry-core/jrt ${JR}/jerry-core/lit
  ${JR}/jerry-core/parser ${JR}/jerry-core/parser/js ${JR}/jerry-core/parser/regexp ${JR}/jerry-core/vm
  ${JR}/jerry-ext/include ${JR}/jerry-ext/include/jerryscript-ext ${JR}/jerry-ext/common ${JR}/jerry-ext/debugger ${JR}/jerry-ext/arg ${JR}/jerry-ext/handle-scope
  ${JR}/jerry-port/default/include)
target_include_directories(jerry PRIVATE ${JR} ${JERRY_INC})
set(JERRY_DEF JERRY_NDEBUG JERRY_HEAPDUMP JERRY_REF_TRACKER JERRY_FUNCTION_NAME JERRY_FUNCTION_BACKTRACE JERRY_CPOINTER_32_BIT=0
  JERRY_DEBUGGER=1 JERRY_LINE_INFO=0 JERRY_PARSER=1 JERRY_ERROR_MESSAGES=1 JERRY_LOGGING=1 JERRY_SNAPSHOT_EXEC=1 JERRY_SNAPSHOT_SAVE=1
  JERRY_MEM_STATS=1 JERRY_ES2015=1 JERRY_ES2015_BUILTIN_TYPEDARRAY=1 JERRY_ES2015_BUILTIN_SET=1 JERRY_ES2015_BUILTIN_PROMISE=1
  JERRY_ES2015_BUILTIN_PROXY=1 JERRY_ES2015_MODULE_SYSTEM=1 JERRY_ES2015_BUILTIN_MAP=1 JERRY_ES2015_BUILTIN_WEAKMAP=0
  JERRY_ES2015_BUILTIN_WEAKSET=0 JERRY_ES2015_BUILTIN_DATAVIEW=0 JERRY_ES2015_BUILTIN_REFLECT=0 JERRY_EXTERNAL_CONTEXT=1
  INPUTJS_BUFFER_SIZE=65536 SNAPSHOT_BUFFER_SIZE=65536 BMS_TASK_HEAP_SIZE=64 JS_TASK_HEAP_SIZE=64)
target_compile_definitions(jerry PRIVATE ${JERRY_DEF})

# --- freetype
set(FTM autofit/autofit base/ftbase base/ftbbox base/ftbitmap base/ftdebug base/ftglyph base/ftinit base/ftmm base/ftstroke
  base/ftsynth base/ftsystem base/ftfstype base/ftgasp base/ftwinfnt base/ftpfr base/ftbdf base/ftcid base/ftgxval base/ftotval
  base/ftpatent base/fttype1 bdf/bdf cache/ftcache cff/cff cid/type1cid gzip/ftgzip lzw/ftlzw pcf/pcf pfr/pfr psaux/psaux pshinter/pshinter
  psnames/psmodule raster/raster sdf/sdf sfnt/sfnt smooth/smooth svg/svg truetype/truetype type1/type1 type42/type42 winfonts/winfnt)
list(TRANSFORM FTM PREPEND ${FT}/src/)
list(TRANSFORM FTM APPEND .c)
add_library(ft STATIC ${FTM})
target_include_directories(ft PUBLIC ${FT}/include)
target_compile_definitions(ft PRIVATE FT2_BUILD_LIBRARY)

file(GLOB SECC ${SEC}/src/*.c)
add_library(sec STATIC ${SECC})
target_include_directories(sec PUBLIC ${SEC}/include)

# --- Grafik und Oberflaeche
file(GLOB_RECURSE GUC ${GU}/frameworks/*.cpp)
list(FILTER GUC EXCLUDE REGEX "hal_tick|hi_fbdev|gfx_engines|graphic_timer")
file(GLOB_RECURSE UIC ${UI}/frameworks/*.cpp)
list(FILTER UIC EXCLUDE REGEX "/ohos/|/hi3516/|/svg|_svg|/window/|ui_font_manager|ui_screenshot|ui_surface_view|ui_video|path_animator|offset_path|transition_animator|linear_gradient_builder|view_transition|flex_layout_|screen_device_proxy|shaping|line_break")
set(UI_INC ${CMAKE_CURRENT_SOURCE_DIR}/konfig ${GU}/interfaces/innerkits ${GU}/interfaces/kits ${GU}/interfaces/kits/gfx_utils ${GU}/frameworks
  ${UI}/interfaces/kits ${UI}/interfaces/innerkits ${UI}/frameworks ${UI}/frameworks/dock ${UI}/interfaces/innerkits/common ${UI}/interfaces/innerkits/dock
  ${UI}/interfaces/innerkits/font ${UI}/interfaces/kits/animator ${UI}/interfaces/kits/common ${UI}/interfaces/kits/components ${UI}/interfaces/kits/dfx
  ${UI}/interfaces/kits/events ${UI}/interfaces/kits/font ${UI}/interfaces/kits/layout ${UI}/interfaces/kits/themes ${Q}/third_party_cJSON)
set(PF_DEF PF_LITE_KONFIG ENABLE_OHOS_GRAPHIC_UTILS_PRODUCT_CONFIG=1 GRAPHIC_ENABLE_ELEMENT_TRANSITION_FLAG=0 GRAPHIC_ENABLE_PATH_ANIMATOR_FLAG=0
  GRAPHIC_ENABLE_TRANSITION_ANIM_FLAG=0 GRAPHIC_ENABLE_COMPONENT_GRADIENT_FLAG=0 ENABLE_CANVAS_EXTEND=0)
add_library(ui STATIC ${GUC} ${UIC} ${Q}/third_party_cJSON/cJSON.c)
target_include_directories(ui PUBLIC ${UI_INC})
target_compile_definitions(ui PUBLIC ${PF_DEF})
target_link_libraries(ui PUBLIC ft sec)

# --- ACE-Lite-Engine
set(A ${ACE}/frameworks)
file(GLOB_RECURSE ACC ${A}/src/core/*.cpp)
list(FILTER ACC EXCLUDE REGEX "/test/|ace_ability.cpp|/maplejs/|component_flex|flex_layout_utils|/svg|_svg|element_transition|transition_executor|transition_parser|keyframes_|component_animation|path_parser|gradient|page_transition|syscap")
set(ACE_INC ${CMAKE_CURRENT_SOURCE_DIR}/konfig ${A}/targets/simulator ${A}/targets ${ACE}/interfaces/inner_api/builtin/async ${ACE}/interfaces/inner_api/builtin/base
  ${ACE}/interfaces/inner_api/builtin/jsi ${ACE}/interfaces/inner_api/builtin ${A}/include/context ${A}/include/base ${A}/include/modules ${A}/include/resource ${A}/include
  ${A}/src/core ${A}/src/core/animation ${A}/src/core/base ${A}/src/core/components ${A}/src/core/context ${A}/src/core/directive ${A}/src/core/router
  ${A}/src/core/modules ${A}/src/core/modules/presets ${A}/src/core/stylemgr ${A}/src/core/wrapper ${A}/src/core/dialog ${A}/common/log ${A}/common/memory ${A}/common/memory/cache
  ${A}/common/utils ${A}/native_engine ${A}/native_engine/jsi ${A}/native_engine/async ${A}/module_manager ${UT}/timer_task/include ${UT}/include ${UT}/js/builtin/common/include
  ${UT}/js/builtin/filekit/include)
add_executable(lite-emu ${ACC} ${A}/common/memory/ace_mem_base.cpp ${A}/common/memory/cache/cache_manager.cpp
  ${A}/common/memory/mem_proc.cpp ${A}/common/memory/memory_heap.cpp ${A}/module_manager/module_manager.cpp ${A}/native_engine/jsi/jsi.cpp
  ${A}/native_engine/async/js_async_work.cpp ${UT}/js/builtin/filekit/src/nativeapi_fs.cpp ${UT}/js/builtin/filekit/src/nativeapi_fs_impl.c
  ${UT}/js/builtin/common/src/nativeapi_common.cpp src/plattform.cpp src/module.cpp src/main.cpp)
target_include_directories(lite-emu PRIVATE ${JR}/jerry-ext/include/jerryscript-ext ${ACE_INC} ${JERRY_INC})
target_compile_definitions(lite-emu PRIVATE ${JERRY_DEF} TARGET_SIMULATOR=1 JS_ENGINE_EXTERNAL_CONTEXT=1 SCREENSIZE_SPECIFIED=1 JS_PROFILER=0)
set_source_files_properties(${A}/src/core/base/js_debugger_config.cpp PROPERTIES COMPILE_OPTIONS "-include;${CMAKE_CURRENT_SOURCE_DIR}/konfig/ausgabe.h")
set_source_files_properties(src/main.cpp PROPERTIES COMPILE_OPTIONS -fno-access-control)
target_link_libraries(lite-emu PRIVATE -Wl,--start-group ui ft sec jerry -Wl,--end-group m pthread)
