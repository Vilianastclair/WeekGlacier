// Run on a private desktop so the test never activates the user's windows.
// Link with the runner's transition, renderer, single_instance and Flutter wrapper.
#include "vortex_transition.h"
#include <cstdio>
#include <dwmapi.h>

namespace {
VortexTransition* transition = nullptr;
struct DelayedFlutter : flutter::BinaryMessenger {
  void Send(const std::string&, const uint8_t*, size_t,
            flutter::BinaryReply) const override {}
  void SetMessageHandler(const std::string&, flutter::BinaryMessageHandler) override {}
};
LRESULT CALLBACK Proc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
  if (transition) {
    auto result = transition->Handle(msg, wp, lp);
    if (result) return *result;
  }
  return DefWindowProcW(hwnd, msg, wp, lp);
}
int Probe() {
  WNDCLASSW wc{};
  wc.hInstance = GetModuleHandleW(nullptr);
  wc.lpfnWndProc = Proc;
  wc.lpszClassName = L"WeekGlacierPlacementProbe";
  if (!RegisterClassW(&wc)) return 2;
  HWND hwnd = CreateWindowW(wc.lpszClassName, L"Placement probe", WS_OVERLAPPEDWINDOW,
                            50, 50, 440, 360, nullptr, nullptr, wc.hInstance, nullptr);
  if (!hwnd) return 3;
  BOOL disabled = TRUE;
  DwmSetWindowAttribute(hwnd, DWMWA_TRANSITIONS_FORCEDISABLED, &disabled, sizeof(disabled));
  ShowWindow(hwnd, SW_SHOWMAXIMIZED);
  DelayedFlutter messenger;
  {
    VortexTransition effect(hwnd, &messenger,
        [](HMONITOR, const std::wstring&) { return std::optional<POINT>{}; });
    transition = &effect;
    effect.FirstFrame();
    for (auto mode : {"system", "gentle", "liquidGlass"}) {
      if (!effect.SetMode(mode)) return 4;
      for (int i = 0; i < 12; ++i) {
        if (!IsZoomed(hwnd) || IsIconic(hwnd)) return 5;
        if (i % 2) ShowWindow(hwnd, SW_MINIMIZE);
        else SendMessageW(hwnd, WM_SYSCOMMAND, SC_MINIMIZE, 0);
        if (!IsIconic(hwnd)) {
          printf("%s: minimize did not commit at cycle %d\n", mode, i);
          return 6;
        }
        if (i % 2) ShowWindow(hwnd, SW_RESTORE);
        else SendMessageW(hwnd, WM_SYSCOMMAND, SC_RESTORE, 0);
        MSG msg;
        while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) DispatchMessageW(&msg);
        if (IsIconic(hwnd) || !IsZoomed(hwnd)) return 7;
      }
      SendMessageW(hwnd, WM_SYSCOMMAND, SC_RESTORE, 0);
      if (IsZoomed(hwnd) || IsIconic(hwnd)) return 8;
      SendMessageW(hwnd, WM_SYSCOMMAND, SC_MAXIMIZE, 0);
      printf("%s: 12 cycles and unmaximize OK\n", mode);
    }
    transition = nullptr;
  }
  DestroyWindow(hwnd);
  return 0;
}
}
int main() {
  auto original = GetThreadDesktop(GetCurrentThreadId());
  auto name = L"WeekGlacierTest-" + std::to_wstring(GetCurrentProcessId());
  auto desktop = CreateDesktopW(name.c_str(), nullptr, nullptr, 0, GENERIC_ALL, nullptr);
  if (!desktop || !SetThreadDesktop(desktop)) { printf("desktop error %lu\n", GetLastError()); return 1; }
  int result = Probe();
  SetThreadDesktop(original);
  CloseDesktop(desktop);
  printf("result=%d\n", result);
  return result;
}
