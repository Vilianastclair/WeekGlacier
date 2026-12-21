// Only the disposable, unregistered Home and Cloud windows may be saved.
import XCTest
import AppKit
import Vision
final class JourneyTests: XCTestCase {
    private let app = XCUIApplication(bundleIdentifier:"com.viliana.weekglacier")
    private var window:XCUIElement {
        let all=app.windows.allElementsBoundByIndex
        if let biggest=all.max(by:{ ($0.frame.width*$0.frame.height) < ($1.frame.width*$1.frame.height) }),
           biggest.frame.width > 100 && biggest.frame.height > 100 { return biggest }
        return app.windows.firstMatch
    }
    private func normalize(_ text:String)->String { text.filter{!$0.isWhitespace}.lowercased() }
    private func lines() throws -> [(String, CGRect)] {
        let req = VNRecognizeTextRequest()
        req.recognitionLanguages=["zh-Hans","en-US"]; req.recognitionLevel = .accurate; req.usesLanguageCorrection=false
        try VNImageRequestHandler(data:window.screenshot().pngRepresentation).perform([req])
        return (req.results ?? []).compactMap { line in
            guard let s=line.topCandidates(1).first?.string else {return nil}
            return (s,line.boundingBox)
        }
    }
    private func visible(_ term:String, seconds:TimeInterval=8) throws -> CGRect? {
        let until=Date().addingTimeInterval(seconds)
        repeat {if let obj=try lines().first(where:{normalize($0.0).contains(normalize(term))}) {return obj.1}
            Thread.sleep(forTimeInterval:0.35)
        } while Date()<until
        return nil
    }
    private func capturePublic(_ name:String) throws {
        let a=XCTAttachment(screenshot:window.screenshot()); a.name="WeekGlacier-first-install-"+name; a.lifetime = .keepAlways; add(a)
        print("INITIAL "+name+": "+(try lines().map{$0.0}.joined(separator:" / ")))
    }
    private func requireRect(_ term:String, _ seconds:TimeInterval=10) throws -> CGRect {
        guard let box=try visible(term,seconds:seconds) else {
            print("WG_DIAG missing_control_index=\(knownControlIndex(term))")
            throw NSError(domain:"InstalledUI",code:1,userInfo:[NSLocalizedDescriptionKey:"Missing visible control: "+term])
        }; return box
    }
    private func knownControlIndex(_ label:String) -> Int {
        let labels=["新建日程","留空","保存日程","设置","外观与布局","皮肤与外观","浅色","保存外观","云服务","在浏览器中登录","完成","通知与更新","检查更新","周五"]
        return labels.firstIndex(of:label) ?? -1
    }
    private func tap(_ text:String) throws {
        let button=app.buttons.matching(NSPredicate(format:"label == %@ OR identifier == %@", text, text)).firstMatch
        if button.exists && button.isHittable {button.click();return}
        print("WG_DIAG looking_for_control_index=\(knownControlIndex(text))")
        let box=try requireRect(text)
        window.coordinate(withNormalizedOffset:CGVector(dx:box.midX,dy:1-box.midY)).click()
    }
    private func rail(_ label:String, _ fallback:CGFloat) throws {
        let button=app.buttons.matching(NSPredicate(format:"label == %@ OR identifier == %@", label, label)).firstMatch
        if button.waitForExistence(timeout:4) && button.isHittable {button.click();return}
        print("WG_DIAG rail_position_fallback=\(knownControlIndex(label))")
        point(0.033,fallback)
    }
    private func point(_ x:CGFloat,_ y:CGFloat) { window.coordinate(withNormalizedOffset:CGVector(dx:x,dy:y)).click() }
    private func prepareUserData() throws {
        try rail("新建日程",0.162)
        try tap("留空")
        app.typeText("Orchid61")
        try tap("保存日程")
        _ = try requireRect("周五")
        try rail("设置",0.945)
        try tap("外观与布局");try tap("皮肤与外观")
        try tap("浅色");try tap("保存外观")
        _ = try requireRect("浅色")
        app.typeKey(.escape,modifierFlags:[]); Thread.sleep(forTimeInterval:0.4)
        // A settings sheet may return to its home before closing.
        if try visible("周五",seconds:1)==nil {app.typeKey(.escape,modifierFlags:[])}
        _ = try requireRect("周五")
    }
    private func post(_ path:String, _ data:Data) throws {
        var r=URLRequest(url:URL(string:"http://127.0.0.1:48751/"+path)!)
        r.httpMethod="POST";r.httpBody=data;r.timeoutInterval=10
        let conf=URLSessionConfiguration.ephemeral;conf.httpCookieStorage=nil
        let session=URLSession(configuration:conf)
        let done=DispatchSemaphore(value:0)
        var status=0;var transportCode=0
        session.dataTask(with:r){_,response,err in status=(response as? HTTPURLResponse)?.statusCode ?? 0;transportCode=(err as NSError?)?.code ?? 0;done.signal()}.resume()
        guard done.wait(timeout:.now()+12) == .success,status==204 else {
            print("WG_DIAG local_http=\(status) transport=\(transportCode)")
            throw NSError(domain:"Fixture",code:status,userInfo:[NSLocalizedDescriptionKey:"Local fixture did not acknowledge "+path])
        }
        session.finishTasksAndInvalidate()
    }
    func testStartSignIn() throws {
        continueAfterFailure=false
        app.activate(); XCTAssertTrue(window.waitForExistence(timeout:30))
        do {try prepareUserData()} catch {try capturePublic("synthetic-planner");throw error}
        try rail("云服务",0.889)
        try tap("在浏览器中登录")
        let until=Date().addingTimeInterval(35)
        var browser: NSRunningApplication?
        repeat {
            // Deliver Launch Services notifications on XCTest's main run loop while the planner checks its server.
            RunLoop.current.run(until:Date().addingTimeInterval(0.35))
            if let active=NSWorkspace.shared.runningApplications.first(where:{$0.bundleIdentifier=="com.apple.Safari" && !$0.isTerminated}) {browser=active;break}
        } while Date()<until
        guard let safari=browser,let bundle=safari.bundleURL else {
            let observation=try lines().map{$0.0}.joined(separator:" ")
            let known=["等待浏览器","正在检查","无法打开浏览器","无法连接","注册","在浏览器中登录","服务器","周五"]
            for (i,word) in known.enumerated() where observation.contains(word) {print("WG_DIAG initial_window_status=\(i)")}
            throw NSError(domain:"NoOfficialBrowserWindow",code:1)
        }
        // Use the exact GUI-session application URL rather than the global Safari registration.
        let actual=XCUIApplication(url:bundle);actual.activate();actual.typeKey("l",modifierFlags:.command)
        let fields=actual.descendants(matching:.textField).allElementsBoundByIndex
        var found=false
        for field in fields {
            guard let text=field.value as? String, let u=URLComponents(string:text),u.scheme=="https",u.host=="cloud.viliana.cn",u.path=="/v1/auth/authorize" else {continue}
            // The public authorization request is only handed to the isolated registration browser.
            print("WG_DIAG observed_first_party_page")
            try post("first-sign-in",Data(text.utf8)); found=true
            actual.typeKey("w",modifierFlags:.command);break
        }
        XCTAssertTrue(found,"The browser did not expose the intended normal registration page")
    }
    private func readProfile(_ key:String, openCloud:Bool) throws {
        guard let current=NSRunningApplication.runningApplications(withBundleIdentifier:"com.viliana.weekglacier").first,
              current.bundleURL?.lastPathComponent=="WeekGlacier.app" else {throw NSError(domain:"ExpectedRunningPlanner",code:1)}
        for safari in NSRunningApplication.runningApplications(withBundleIdentifier:"com.apple.Safari") where !safari.isTerminated {
            safari.terminate()
        }
        Thread.sleep(forTimeInterval:0.5)
        current.activate(options:[.activateIgnoringOtherApps])
        app.activate();XCTAssertTrue(window.waitForExistence(timeout:15))
        Thread.sleep(forTimeInterval:0.4)
        if openCloud {_ = try requireRect("周五");try rail("云服务",0.889)}
        else if try visible("云服务",seconds:4)==nil {
            window.coordinate(withNormalizedOffset:CGVector(dx:0.5,dy:0.015)).click()
            Thread.sleep(forTimeInterval:0.5)
            if try visible("云服务",seconds:4)==nil, try visible("周五",seconds:2) != nil {
                print("WG_DIAG reopening_cloud_for_baseline")
                try rail("云服务",0.889)
            }
        }
        do {
            _ = try requireRect("云服务",12)
        } catch {
            let a=XCTAttachment(screenshot:window.screenshot()); a.name="WeekGlacier-baseline-fail"; a.lifetime = .keepAlways; add(a)
            let b=XCTAttachment(screenshot:XCUIScreen.main.screenshot()); b.name="WeekGlacier-screen-fail"; b.lifetime = .keepAlways; add(b)
            let front=NSWorkspace.shared.frontmostApplication?.bundleIdentifier ?? "none"
            let wins=app.windows.allElementsBoundByIndex
            let w=Int(window.frame.width); let h=Int(window.frame.height)
            let ocr=(try? lines().map{$0.0}) ?? []
            print("WG_DIAG baseline_diag front=\(front) wins=\(wins.count) frame=\(w)x\(h) ocr_n=\(ocr.count)")
            throw error
        }
        let limit=Date().addingTimeInterval(40)
        repeat {
            let current=try lines().map{$0.0}
            if current.contains(where:{$0.lowercased().contains("smoke") || $0.lowercased().contains("example")}) {
                try post("profile-"+key,try JSONSerialization.data(withJSONObject:current));break
            }
            if Date()>limit {throw NSError(domain:"ProtectedAccountLabel",code:1,userInfo:[NSLocalizedDescriptionKey:"No protected account label appeared in the cloud panel"])}
            Thread.sleep(forTimeInterval:0.4)
        } while true
        // No test screenshots or screenshots of the browser are exported.
        try tap("完成"); _ = try requireRect("周五")
    }
    func testSignedInBaseline() throws {
        continueAfterFailure=false;try readProfile("a",openCloud:false)
        app.typeKey("q",modifierFlags:.command)
    }
    func testRelaunchedPlanner() throws {
        continueAfterFailure=false;try readProfile("b",openCloud:true)
        let planner=XCTAttachment(screenshot:window.screenshot())
        planner.name="WeekGlacier-successor-planner";planner.lifetime = .keepAlways;add(planner)
    }
    func testRestartChoices() throws {
        continueAfterFailure=false
        // The signed baseline was opened by LaunchServices. No input initiates
        // the first check or grants permission for this foreground restart.
        let restart = app.buttons["SPUUserUpdateChoiceInstall"]
        let later = app.buttons["SPUUserUpdateChoiceDismiss"]
        guard restart.waitForExistence(timeout:380) else {
            print("WG_DIAG prepared_prompt_absent")
            XCTFail("No ready prompt after the background download window");return
        }
        print("WG_DIAG prepared_prompt_present")
        guard later.isHittable else {print("WG_DIAG postpone_absent");XCTFail("Missing postpone action");return}
        let restartWords = ["relaunch", "重新启动", "重新打开", "重启"]
        func isReady() -> Bool {
            restartWords.contains { (restart.label+" "+restart.title).localizedCaseInsensitiveContains($0) }
        }
        guard isReady() else {print("WG_DIAG present_before_download");XCTFail("Expected relaunch, not download");return}
        let prompt = app.windows.containing(.button, identifier:"SPUUserUpdateChoiceInstall").firstMatch
        let image = XCTAttachment(screenshot:prompt.screenshot())
        image.name="WeekGlacier-ready-to-restart";image.lifetime = .keepAlways;add(image)
        func current() -> NSRunningApplication? {
            NSRunningApplication.runningApplications(withBundleIdentifier:"com.viliana.weekglacier")
                .first { !$0.isTerminated && $0.bundleURL?.path.hasSuffix("/Applications/WeekGlacierJourney/WeekGlacier.app")==true }
        }
        let old = try XCTUnwrap(current())
        later.click()
        _ = try requireRect("周五")
        XCTAssertEqual(current(),old)
        print("WG_DIAG postponed_in_original_planner")
        try rail("设置",0.945)
        try tap("通知与更新");try tap("检查更新")
        guard restart.waitForExistence(timeout:20),isReady() else {
            print("WG_DIAG manual_restart_absent");XCTFail("Prepared update did not reopen in settings");return
        }
        restart.click()
        print("WG_DIAG confirmed_restart")
        // The production updater intentionally waits until this settings route closes.
        // No settings value was edited in this test. Do not manipulate the installed app.
        let deadline=Date().addingTimeInterval(30)
        var leftSettings=false
        while Date()<deadline {
            guard current()==old else {leftSettings=true;break}
            let close=app.buttons.matching(NSPredicate(format:"label == %@ OR identifier == %@", "关闭设置", "关闭设置")).firstMatch
            let back=app.buttons.matching(NSPredicate(format:"label == %@ OR identifier == %@", "返回设置", "返回设置")).firstMatch
            if close.exists && close.isHittable {
                close.click()
            } else if try visible("本机设置",seconds:0.5) != nil {
                app.typeKey(.escape,modifierFlags:[])
            } else if back.exists && back.isHittable {
                back.click()
            } else if try visible("取消",seconds:0.6) != nil {
                app.typeKey(.escape,modifierFlags:[])
            } else if try visible("周五",seconds:1) != nil,
                      try visible("本机设置",seconds:0.5) == nil,
                      try visible("取消",seconds:0.5) == nil {
                print("WG_DIAG returned_to_planner")
                leftSettings=true;break
            }
            Thread.sleep(forTimeInterval:0.45)
        }
        XCTAssertTrue(leftSettings,"Expected the settings modal to close before Sparkle saves and relaunches")
    }
}
