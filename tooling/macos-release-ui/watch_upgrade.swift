import AppKit
import Foundation
let args=CommandLine.arguments
guard args.count==5, let baseline=Int(args[3]),let successor=Int(args[4]), successor>baseline else {exit(2)}
let target=URL(fileURLWithPath:args[1]).standardizedFileURL
let root=URL(fileURLWithPath:args[2])
let id="com.viliana.weekglacier"
func installed()->String? {
   guard let dict=NSDictionary(contentsOf:target.appendingPathComponent("Contents/Info.plist")) else{return nil}
   return dict["CFBundleVersion"] as? String
}
func own()->NSRunningApplication? {
   NSRunningApplication.runningApplications(withBundleIdentifier:id).first{ $0.bundleURL?.standardizedFileURL==target && !$0.isTerminated }
}
func record(_ file:String,_ string:String)throws {try string.write(to:root.appendingPathComponent(file),atomically:true,encoding:.utf8)}
guard installed()==String(baseline),own()==nil else{print("Expected the closed baseline");exit(1)}
// Only the old version is explicitly opened. B must come from Sparkle.
let opts=NSWorkspace.OpenConfiguration()
var launched:pid_t=0, failure=false
NSWorkspace.shared.openApplication(at:target,configuration:opts){app,error in
  if let a=app,error==nil {
    launched=a.processIdentifier
    do {try record("old-started",String(launched))} catch {failure=true}
  }else{failure=true}
}
let deadline=Date().addingTimeInterval(500)
var otherFront=false
let browserIDs=["com.apple.Safari","com.google.Chrome","org.mozilla.firefox","com.google.Chrome.forTesting","com.apple.SecurityAgent","com.apple.LocalAuthentication.UIAgent","com.apple.CoreServicesUIAgent"]
while Date()<deadline {
  RunLoop.main.run(until:Date().addingTimeInterval(0.12))
  if failure {break}
  if let f=NSWorkspace.shared.frontmostApplication?.bundleIdentifier,browserIDs.contains(f) {otherFront=true}
  if launched != 0, installed()==String(successor),let b=own(),b.processIdentifier != launched {
    guard !otherFront else{print("Unexpected browser or system authorization foreground");exit(1)}
    try record("processes.json","{\"old_pid\":\(launched),\"new_pid\":\(b.processIdentifier),\"source_build\":\(baseline),\"installed_build\":\(successor),\"same_bundle_path\":true,\"authorization_ui_seen\":false}")
    print("Sparkle replaced the installed application and started a new process");exit(0)
  }
}
print("Timed out waiting for Sparkle to replace and relaunch the installed application");exit(1)
