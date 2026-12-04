import Flutter
import UIKit

@main
@objc class AppDelegate: FlutterAppDelegate, FlutterImplicitEngineDelegate {
  private var appIconChannel: FlutterMethodChannel?

  override func application(
    _ application: UIApplication,
    didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?
  ) -> Bool {
    return super.application(application, didFinishLaunchingWithOptions: launchOptions)
  }

  func didInitializeImplicitFlutterEngine(_ engineBridge: FlutterImplicitEngineBridge) {
    GeneratedPluginRegistrant.register(with: engineBridge.pluginRegistry)
    let channel = FlutterMethodChannel(
      name: "weekglacier/app_icon",
      binaryMessenger: engineBridge.applicationRegistrar.messenger()
    )
    appIconChannel = channel
    channel.setMethodCallHandler { call, result in
      guard call.method == "setSkinIcon" else {
        return result(FlutterMethodNotImplemented)
      }
      let skin = (call.arguments as? [String: Any])?["skin"] as? String ?? (call.arguments as? String)
      let target: String?
      switch skin {
      case "moonstone":
        target = nil
      case "amethyst", "rose_quartz", "champagne", "glacier", "graphite":
        target = "AppIcon-\(skin!)"
      default:
        return result(false)
      }
      let apply = {
        guard UIApplication.shared.supportsAlternateIcons else {
          result(false)
          return
        }
        if UIApplication.shared.alternateIconName == target {
          result(true)
          return
        }
        UIApplication.shared.setAlternateIconName(target) { error in
          result(error == nil)
        }
      }
      if Thread.isMainThread {
        apply()
      } else {
        DispatchQueue.main.async(execute: apply)
      }
    }
  }
}
