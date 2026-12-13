require 'xcodeproj'
base = File.expand_path(ARGV.fetch(0))
proj = Xcodeproj::Project.new(File.join(base, 'Journey.xcodeproj'))
app = proj.new_target(:application, 'Harness', :osx, '12.0')
group = proj.main_group.new_group('Sources')
app.source_build_phase.add_file_reference(group.new_file(File.join(base, 'main.m')))
tests = proj.new_target(:ui_test_bundle, 'JourneyTests', :osx, '12.0')
tests.add_dependency(app)
tests.source_build_phase.add_file_reference(group.new_file(File.join(base, 'Journey.swift')))
[[app, 'com.viliana.test.harness'],[tests, 'com.viliana.test.journey']].each do |t, bundle|
  t.build_configurations.each do |c|
    c.build_settings.update({'GENERATE_INFOPLIST_FILE'=>'YES', 'CODE_SIGN_IDENTITY'=>'-', 'DEVELOPMENT_TEAM'=>'',
       'CODE_SIGN_STYLE'=>'Manual', 'PRODUCT_BUNDLE_IDENTIFIER'=>bundle, 'SWIFT_VERSION'=>'5.0'})
    c.build_settings['TEST_TARGET_NAME']='Harness' if t==tests
  end
end
proj.save
s=Xcodeproj::XCScheme.new
s.add_build_target(app);s.add_test_target(tests);s.set_launch_target(app);s.save_as(proj.path, 'Journey')
