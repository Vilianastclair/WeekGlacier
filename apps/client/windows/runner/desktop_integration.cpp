#include "desktop_integration.h"

#include <propkey.h>
#include <propsys.h>
#include <propvarutil.h>
#include <shlobj.h>
#include <shobjidl.h>
#include <wrl/client.h>

#include <algorithm>
#include <flutter/standard_method_codec.h>
#include <iterator>

#include "brand_identity.h"
#include "resource.h"
#include "vortex_transition.h"

namespace {
constexpr UINT kTrayMessage = WM_APP + 101;
constexpr UINT kOpen = 1;
constexpr UINT kExit = 2;

struct SkinIconSpec {
  WORD resource_id;
  int icon_index;
};

std::optional<SkinIconSpec> LookupSkinIcon(const std::string& skin) {
  if (skin == "moonstone") return SkinIconSpec{IDI_ICON_MOONSTONE, 1};
  if (skin == "amethyst") return SkinIconSpec{IDI_ICON_AMETHYST, 2};
  if (skin == "rose_quartz") return SkinIconSpec{IDI_ICON_ROSE_QUARTZ, 3};
  if (skin == "champagne") return SkinIconSpec{IDI_ICON_CHAMPAGNE, 4};
  if (skin == "glacier") return SkinIconSpec{IDI_ICON_GLACIER, 5};
  if (skin == "graphite") return SkinIconSpec{IDI_ICON_GRAPHITE, 6};
  return std::nullopt;
}

std::wstring Wide(const std::string& text) {
  if (text.empty()) return {};
  const auto size = MultiByteToWideChar(CP_UTF8, 0, text.data(),
                                      static_cast<int>(text.size()), nullptr, 0);
  std::wstring result(size, L'\0');
  MultiByteToWideChar(CP_UTF8, 0, text.data(), static_cast<int>(text.size()),
                      result.data(), size);
  return result;
}

template <size_t N>
void CopyText(wchar_t (&destination)[N], const std::wstring& value) {
  size_t length = std::min(value.size(), N - 1);
  if (length && value[length - 1] >= 0xD800 && value[length - 1] <= 0xDBFF) --length;
  wmemcpy(destination, value.data(), length);
  destination[length] = 0;
}

std::string StringArg(const flutter::EncodableMap& map, const char* key) {
  const auto found = map.find(flutter::EncodableValue(key));
  if (found == map.end()) return {};
  const auto value = std::get_if<std::string>(&found->second);
  return value ? *value : std::string{};
}

std::wstring GetExecutablePath() {
  std::wstring path(MAX_PATH, L'\0');
  while (true) {
    const DWORD length =
        GetModuleFileNameW(nullptr, path.data(), static_cast<DWORD>(path.size()));
    if (length == 0) return {};
    if (length < path.size()) {
      path.resize(length);
      return path;
    }
    if (path.size() >= 32768) return {};
    path.resize(path.size() * 2);
  }
}

std::wstring NormalizePath(const std::wstring& path) {
  if (path.empty()) return {};
  const DWORD needed = GetFullPathNameW(path.c_str(), 0, nullptr, nullptr);
  if (needed == 0) return path;
  std::wstring full(needed, L'\0');
  const DWORD written = GetFullPathNameW(path.c_str(), needed, full.data(), nullptr);
  if (written == 0 || written >= needed) return path;
  full.resize(written);
  if (full.rfind(L"\\\\?\\", 0) == 0) {
    full.erase(0, 4);
  }
  return full;
}

bool SamePath(const std::wstring& a, const std::wstring& b) {
  if (a.empty() || b.empty()) return false;
  const std::wstring na = NormalizePath(a);
  const std::wstring nb = NormalizePath(b);
  return CompareStringOrdinal(na.c_str(), -1, nb.c_str(), -1, TRUE) == CSTR_EQUAL;
}

std::wstring KnownFolderShortcut(REFKNOWNFOLDERID folder_id) {
  PWSTR folder = nullptr;
  if (FAILED(SHGetKnownFolderPath(folder_id, 0, nullptr, &folder)) || !folder) {
    return {};
  }
  std::wstring path(folder);
  CoTaskMemFree(folder);
  if (!path.empty() && path.back() != L'\\') path.push_back(L'\\');
  path.append(brand::kShortcutName);
  return path;
}

std::wstring TaskbarPinnedShortcut() {
  PWSTR folder = nullptr;
  if (FAILED(SHGetKnownFolderPath(FOLDERID_RoamingAppData, 0, nullptr, &folder)) || !folder) {
    return {};
  }
  std::wstring path(folder);
  CoTaskMemFree(folder);
  if (!path.empty() && path.back() != L'\\') path.push_back(L'\\');
  path.append(L"Microsoft\\Internet Explorer\\Quick Launch\\User Pinned\\TaskBar\\");
  path.append(brand::kShortcutName);
  return path;
}

bool UpdateShortcutIcon(const std::wstring& lnk_path,
                        const std::wstring& exe_path,
                        int icon_index) {
  if (lnk_path.empty() || exe_path.empty()) return false;
  const DWORD attrs = GetFileAttributesW(lnk_path.c_str());
  if (attrs == INVALID_FILE_ATTRIBUTES || (attrs & FILE_ATTRIBUTE_DIRECTORY) != 0) {
    return false;
  }
  Microsoft::WRL::ComPtr<IShellLinkW> link;
  if (FAILED(CoCreateInstance(CLSID_ShellLink, nullptr, CLSCTX_INPROC_SERVER,
                              IID_PPV_ARGS(&link)))) {
    return false;
  }
  Microsoft::WRL::ComPtr<IPersistFile> file;
  if (FAILED(link.As(&file))) return false;
  if (FAILED(file->Load(lnk_path.c_str(), STGM_READWRITE))) return false;

  wchar_t target[4096]{};
  if (link->GetPath(target, static_cast<int>(std::size(target)), nullptr, 0) != S_OK) {
    return false;
  }
  if (!SamePath(target, exe_path)) return false;

  wchar_t current_icon[4096]{};
  int current_index = -1;
  if (SUCCEEDED(link->GetIconLocation(
          current_icon, static_cast<int>(std::size(current_icon)), &current_index)) &&
      current_index == icon_index && SamePath(current_icon, exe_path)) {
    return false;
  }

  if (FAILED(link->SetIconLocation(exe_path.c_str(), icon_index))) return false;
  if (FAILED(file->Save(lnk_path.c_str(), TRUE))) return false;
  SHChangeNotify(SHCNE_UPDATEITEM, SHCNF_PATHW, lnk_path.c_str(), nullptr);
  return true;
}

void UpdateWindowRelaunchProperties(HWND window,
                                    const std::wstring& exe_path,
                                    int icon_index) {
  if (!window || !IsWindow(window) || exe_path.empty()) return;
  Microsoft::WRL::ComPtr<IPropertyStore> store;
  if (FAILED(SHGetPropertyStoreForWindow(window, IID_PPV_ARGS(&store))) || !store) {
    return;
  }
  auto set_string = [&](REFPROPERTYKEY key, const std::wstring& value) {
    PROPVARIANT pv{};
    if (SUCCEEDED(InitPropVariantFromString(value.c_str(), &pv))) {
      store->SetValue(key, pv);
      PropVariantClear(&pv);
    }
  };
  const std::wstring icon_resource = exe_path + L"," + std::to_wstring(icon_index);
  const std::wstring command = L"\"" + exe_path + L"\"";
  set_string(PKEY_AppUserModel_RelaunchIconResource, icon_resource);
  set_string(PKEY_AppUserModel_RelaunchDisplayNameResource, brand::kProductName);
  set_string(PKEY_AppUserModel_RelaunchCommand, command);
  store->Commit();
}

void RefreshTaskbarTabIcon(HWND window) {
  if (!window || !IsWindow(window) || !IsWindowVisible(window)) return;
  Microsoft::WRL::ComPtr<ITaskbarList> taskbar;
  if (FAILED(CoCreateInstance(CLSID_TaskbarList, nullptr, CLSCTX_INPROC_SERVER,
                              IID_PPV_ARGS(&taskbar))) || !taskbar) {
    return;
  }
  if (FAILED(taskbar->HrInit())) return;
  const bool active = GetForegroundWindow() == window;
  taskbar->DeleteTab(window);
  taskbar->AddTab(window);
  if (active) {
    taskbar->ActivateTab(window);
  }
}

int ScaledMetric(int metric, UINT dpi) {
  using GetSystemMetricsForDpiFn = int(WINAPI*)(int, UINT);
  static const auto fn = reinterpret_cast<GetSystemMetricsForDpiFn>(
      GetProcAddress(GetModuleHandleW(L"user32.dll"), "GetSystemMetricsForDpi"));
  if (fn && dpi >= 96) {
    const int value = fn(metric, dpi);
    if (value > 0) return value;
  }
  return GetSystemMetrics(metric);
}

UINT WindowDpi(HWND window) {
  using GetDpiForWindowFn = UINT(WINAPI*)(HWND);
  static const auto fn = reinterpret_cast<GetDpiForWindowFn>(
      GetProcAddress(GetModuleHandleW(L"user32.dll"), "GetDpiForWindow"));
  if (fn && window) {
    const UINT dpi = fn(window);
    if (dpi >= 96) return dpi;
  }
  return 96;
}
}  // namespace

DesktopIntegration::DesktopIntegration(HWND window, VortexTransition& vortex, flutter::BinaryMessenger* messenger)
    : window_(window), vortex_(vortex), taskbar_created_(RegisterWindowMessageW(L"TaskbarCreated")) {
  // LoadImage works with the standard Windows activation context. LoadIconMetric
  // requires common-controls v6 and can prevent the whole app from loading.
  icon_ = static_cast<HICON>(LoadImageW(GetModuleHandleW(nullptr),
    MAKEINTRESOURCEW(IDI_APP_ICON), IMAGE_ICON, GetSystemMetrics(SM_CXSMICON),
    GetSystemMetrics(SM_CYSMICON), LR_DEFAULTCOLOR));
  tray_.cbSize = sizeof(tray_);
  tray_.hWnd = window_;
  tray_.uID = 1;
  tray_.guidItem = brand::kTrayGuid;
  tray_.uCallbackMessage = kTrayMessage;
  tray_.hIcon = icon_;
  CopyText(tray_.szTip, brand::kWindowTitle);
  AddTray();
  channel_ = std::make_unique<flutter::MethodChannel<flutter::EncodableValue>>(
    messenger, brand::kDesktopChannel, &flutter::StandardMethodCodec::GetInstance());
  channel_->SetMethodCallHandler([this](const auto& call, auto result) {
    if (call.method_name() == "setWindowMotion") {
      const auto mode = call.arguments() ? std::get_if<std::string>(call.arguments()) : nullptr;
      if (!mode || !vortex_.SetMode(*mode)) {
        result->Error("invalid_arguments", "Unknown window motion"); return;
      }
      result->Success();
    } else if (call.method_name() == "notify") {
      const auto args = call.arguments()
        ? std::get_if<flutter::EncodableMap>(call.arguments()) : nullptr;
      if (!args) { result->Error("invalid_arguments", "Expected notification fields"); return; }
      result->Success(flutter::EncodableValue(Notify(StringArg(*args, "title"),
        StringArg(*args, "body"), StringArg(*args, "eventId"))));
    } else {
      result->NotImplemented();
    }
  });
  app_icon_channel_ = std::make_unique<flutter::MethodChannel<flutter::EncodableValue>>(
    messenger, brand::kAppIconChannel, &flutter::StandardMethodCodec::GetInstance());
  app_icon_channel_->SetMethodCallHandler([this](const auto& call, auto result) {
    if (call.method_name() == "setSkinIcon") {
      const auto args = call.arguments()
        ? std::get_if<flutter::EncodableMap>(call.arguments()) : nullptr;
      if (!args) {
        result->Error("invalid_arguments", "Expected skin icon arguments");
        return;
      }
      const std::string skin = StringArg(*args, "skin");
      if (!LookupSkinIcon(skin)) {
        result->Error("invalid_arguments", "Unknown skin icon");
        return;
      }
      if (!SetSkinIcon(skin)) {
        result->Error("icon_load_failed", "Unable to load skin icon");
        return;
      }
      result->Success(flutter::EncodableValue(true));
    } else {
      result->NotImplemented();
    }
  });
}

DesktopIntegration::~DesktopIntegration() {
  if (app_icon_channel_) app_icon_channel_->SetMethodCallHandler(nullptr);
  if (channel_) channel_->SetMethodCallHandler(nullptr);
  tray_.uFlags = NIF_GUID;
  if (added_) Shell_NotifyIconW(NIM_DELETE, &tray_);
  if (window_ && IsWindow(window_)) {
    SetClassLongPtrW(window_, GCLP_HICON, 0);
    SetClassLongPtrW(window_, GCLP_HICONSM, 0);
    SendMessageW(window_, WM_SETICON, ICON_BIG, 0);
    SendMessageW(window_, WM_SETICON, ICON_SMALL, 0);
    SendMessageW(window_, WM_SETICON, ICON_SMALL2, 0);
  }
  if (big_icon_) DestroyIcon(big_icon_);
  if (icon_) DestroyIcon(icon_);
}

bool DesktopIntegration::AddTray() {
  tray_.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP | NIF_GUID | NIF_SHOWTIP;
  added_ = Shell_NotifyIconW(NIM_ADD, &tray_) != FALSE;
  if (added_) {
    tray_.uVersion = NOTIFYICON_VERSION_4;
    Shell_NotifyIconW(NIM_SETVERSION, &tray_);
  }
  return added_;
}

bool DesktopIntegration::Notify(const std::string& title, const std::string& body,
                                const std::string& event_id) {
  if ((!added_ && !AddTray()) || body.empty()) return false;
  auto notification = tray_;
  notification.uFlags = NIF_GUID | NIF_INFO | NIF_REALTIME;
  notification.dwInfoFlags = NIIF_INFO | NIIF_NOSOUND | NIIF_RESPECT_QUIET_TIME;
  CopyText(notification.szInfoTitle, Wide(title));
  CopyText(notification.szInfo, Wide(body));
  if (!Shell_NotifyIconW(NIM_MODIFY, &notification)) return false;
  notification_event_ = event_id;
  return true;
}

bool DesktopIntegration::SetSkinIcon(const std::string& skin) {
  const auto spec = LookupSkinIcon(skin);
  if (!spec) return false;
  const HINSTANCE module = GetModuleHandleW(nullptr);
  const UINT dpi = WindowDpi(window_);
  const int big_cx = std::max(ScaledMetric(SM_CXICON, dpi), 48);
  const int big_cy = std::max(ScaledMetric(SM_CYICON, dpi), 48);
  const int small_cx = ScaledMetric(SM_CXSMICON, dpi);
  const int small_cy = ScaledMetric(SM_CYSMICON, dpi);
  HICON new_big = static_cast<HICON>(LoadImageW(
      module, MAKEINTRESOURCEW(spec->resource_id), IMAGE_ICON,
      big_cx, big_cy, LR_DEFAULTCOLOR));
  HICON new_small = static_cast<HICON>(LoadImageW(
      module, MAKEINTRESOURCEW(spec->resource_id), IMAGE_ICON,
      small_cx, small_cy, LR_DEFAULTCOLOR));
  if (!new_big || !new_small) {
    if (new_big) DestroyIcon(new_big);
    if (new_small) DestroyIcon(new_small);
    return false;
  }

  const bool skin_changed = current_skin_ != skin;
  current_skin_ = skin;

  HICON old_big = big_icon_;
  HICON old_small = icon_;
  big_icon_ = new_big;
  icon_ = new_small;

  SetClassLongPtrW(window_, GCLP_HICON, reinterpret_cast<LONG_PTR>(big_icon_));
  SetClassLongPtrW(window_, GCLP_HICONSM, reinterpret_cast<LONG_PTR>(icon_));
  SendMessageW(window_, WM_SETICON, ICON_BIG, reinterpret_cast<LPARAM>(big_icon_));
  SendMessageW(window_, WM_SETICON, ICON_SMALL, reinterpret_cast<LPARAM>(icon_));
  SendMessageW(window_, WM_SETICON, ICON_SMALL2, reinterpret_cast<LPARAM>(icon_));
  SetWindowPos(window_, nullptr, 0, 0, 0, 0,
               SWP_FRAMECHANGED | SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE);

  tray_.hIcon = icon_;
  if (added_) {
    NOTIFYICONDATAW update = tray_;
    update.uFlags = NIF_GUID | NIF_ICON;
    Shell_NotifyIconW(NIM_MODIFY, &update);
  }

  const std::wstring exe_path = GetExecutablePath();
  if (!exe_path.empty()) {
    UpdateWindowRelaunchProperties(window_, exe_path, spec->icon_index);
    bool updated_lnk = false;
    updated_lnk |= UpdateShortcutIcon(KnownFolderShortcut(FOLDERID_Programs), exe_path, spec->icon_index);
    updated_lnk |= UpdateShortcutIcon(KnownFolderShortcut(FOLDERID_Desktop), exe_path, spec->icon_index);
    updated_lnk |= UpdateShortcutIcon(TaskbarPinnedShortcut(), exe_path, spec->icon_index);
    if (updated_lnk) {
      SHChangeNotify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST, nullptr, nullptr);
    }
  }

  if (skin_changed) {
    RefreshTaskbarTabIcon(window_);
  }

  if (old_big) DestroyIcon(old_big);
  if (old_small) DestroyIcon(old_small);
  return true;
}

void DesktopIntegration::OpenWindow() {
  vortex_.Open();
  channel_->InvokeMethod("openApp", nullptr);
}

void DesktopIntegration::ShowMenu() {
  HMENU menu = CreatePopupMenu();
  if (!menu) return;
  AppendMenuW(menu, MF_STRING, kOpen, brand::kTrayOpenLabel);
  AppendMenuW(menu, MF_SEPARATOR, 0, nullptr);
  AppendMenuW(menu, MF_STRING, kExit, brand::kTrayExitLabel);
  SetMenuDefaultItem(menu, kOpen, FALSE);
  POINT position{};
  GetCursorPos(&position);
  SetForegroundWindow(window_);
  const UINT action = TrackPopupMenu(menu, TPM_RETURNCMD | TPM_NONOTIFY |
    TPM_RIGHTBUTTON, position.x, position.y, 0, window_, nullptr);
  DestroyMenu(menu);
  if (action == kExit) {
    DestroyWindow(window_);
  } else {
    if (action == kOpen) OpenWindow();
    PostMessageW(window_, WM_NULL, 0, 0);
  }
}

std::optional<LRESULT> DesktopIntegration::Handle(UINT message, WPARAM wparam,
                                                  LPARAM lparam) {
  if (message == taskbar_created_) { added_ = false; AddTray(); return 0; }
  if (message == WM_CLOSE && (added_ || AddTray())) {
    NOTIFYICONIDENTIFIER id{};
    id.cbSize = sizeof(id); id.hWnd = window_; id.uID = tray_.uID; id.guidItem = brand::kTrayGuid;
    RECT r{};
    std::optional<POINT> icon;
    if (SUCCEEDED(Shell_NotifyIconGetRect(&id, &r)) && !IsRectEmpty(&r)) {
      POINT p{(r.left + r.right) / 2, (r.top + r.bottom) / 2};
      if (MonitorFromPoint(p, MONITOR_DEFAULTTONULL)) icon = p;
    }
    vortex_.HideToTray(icon);
    return 0;
  }
  if (message == kTrayMessage) {
    switch (LOWORD(lparam)) {
      case WM_CONTEXTMENU: ShowMenu(); break;
      case NIN_SELECT:
      case NIN_KEYSELECT: OpenWindow(); break;
      case NIN_BALLOONUSERCLICK:
        vortex_.Open();
        channel_->InvokeMethod("openEvent",
          std::make_unique<flutter::EncodableValue>(notification_event_));
        break;
    }
    return 0;
  }
  return std::nullopt;
}
