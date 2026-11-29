#ifndef RUNNER_BRAND_IDENTITY_H_
#define RUNNER_BRAND_IDENTITY_H_

#include <guiddef.h>
#include <windows.h>

namespace brand {

inline constexpr wchar_t kAppName[] = L"WeekGlacier";
inline constexpr wchar_t kWindowTitle[] = L"WeekGlacier \u5468\u8ba1\u5212";
inline constexpr wchar_t kTrayOpenLabel[] = L"\u6253\u5f00 WeekGlacier";
inline constexpr wchar_t kTrayExitLabel[] = L"\u9000\u51fa WeekGlacier";
inline constexpr wchar_t kStartupFailedMessage[] =
    L"WeekGlacier \u542f\u52a8\u5931\u8d25\uff0c\u8bf7\u91cd\u8bd5\u3002";

inline constexpr wchar_t kExecutableName[] = L"weekglacier.exe";
inline constexpr wchar_t kShortcutName[] = L"WeekGlacier.lnk";

inline constexpr wchar_t kWindowClass[] = L"Viliana.WeekGlacier.Window";
inline constexpr wchar_t kVortexWindowClass[] = L"WeekGlacierVortexSurface";

inline constexpr wchar_t kSingleInstanceMutex[] =
    L"Local\\Viliana.WeekGlacier.SingleInstance.v1";
inline constexpr wchar_t kActivateMessage[] =
    L"Viliana.WeekGlacier.Activate.v1";

inline constexpr GUID kTrayGuid = {
    0xa7d4c219,
    0x3b8f,
    0x4e52,
    {0x84, 0x1c, 0x9e, 0x73, 0x2a, 0xd0, 0x6f, 0x41}};

inline constexpr char kDesktopChannel[] = "weekglacier/desktop";
inline constexpr char kVortexChannel[] = "weekglacier/vortex";
inline constexpr char kTimetableOcrChannel[] = "weekglacier/timetable_ocr";
inline constexpr char kAppIconChannel[] = "weekglacier/app_icon";

}  // namespace brand

#endif  // RUNNER_BRAND_IDENTITY_H_
