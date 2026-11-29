import XCTest

final class RunnerTests: XCTestCase {
  func testWeekGlacierBundleMetadata() throws {
    let bundle = Bundle.main
    let identifier = try XCTUnwrap(bundle.bundleIdentifier)
    XCTAssertTrue(["com.viliana.weekglacier", "com.viliana.weekglacier.smoke"].contains(identifier))
    XCTAssertEqual(bundle.object(forInfoDictionaryKey: "CFBundleName") as? String, "WeekGlacier")
    XCTAssertEqual(bundle.object(forInfoDictionaryKey: "LSMinimumSystemVersion") as? String, "12.0")
  }
}
