# Release Notes
---

# [1.5.0](https://github.com/arxlang/doukimd/compare/1.4.8...1.5.0) (2026-12-14)


### Bug Fixes

* **release:** Fix the release workflow ([#24](https://github.com/arxlang/doukimd/issues/24)) ([5265881](https://github.com/arxlang/doukimd/commit/52658819bd6925280ab15bf26d051e7b08f9a15f))


### Features

* add canonical routing, source selection and a public page catalog ([#30](https://github.com/arxlang/doukimd/issues/30)) ([431a450](https://github.com/arxlang/doukimd/commit/431a450f4dd3dff9010529b6e8c54c996740a9b8))
* add catalog-backed content collections for templates ([#32](https://github.com/arxlang/doukimd/issues/32)) ([80ac43f](https://github.com/arxlang/doukimd/commit/80ac43f6608d99a8cfc6d89523290d30ac7f4b45))
* **plugins:** publish generated artifacts with the site ([#33](https://github.com/arxlang/doukimd/issues/33)) ([04f8846](https://github.com/arxlang/doukimd/commit/04f8846e9fd2ce22c913630fd95b57759b8f489e))
* **publishing:** add collection feeds, sitemaps and Git-backed page metadata ([#34](https://github.com/arxlang/doukimd/issues/34)) ([c0ea322](https://github.com/arxlang/doukimd/commit/c0ea322ee193595eb7e6957ad433746fb4ffe1ff))
* **search:** index template content and support multilingual themes ([#35](https://github.com/arxlang/doukimd/issues/35)) ([53592e6](https://github.com/arxlang/doukimd/commit/53592e6203adb0eab0699e4243cf03a2aed67a18))
* **theme:** support independent themes and validated template URLs ([#31](https://github.com/arxlang/doukimd/issues/31)) ([cc57103](https://github.com/arxlang/doukimd/commit/cc57103fcf91b78f2846e5806c264c598cb13938))

## [1.4.8](https://github.com/arxlang/doukimd/compare/1.4.7...1.4.8) (2026-11-20)


### Bug Fixes

* **perf:** Improve usage of the data in memory ([#23](https://github.com/arxlang/doukimd/issues/23)) ([64c56e4](https://github.com/arxlang/doukimd/commit/64c56e40927cd1b57b9329d85993efafd1fd0eb0))

## [1.4.7](https://github.com/arxlang/doukimd/compare/1.4.6...1.4.7) (2026-11-20)


### Bug Fixes

* **api:** resolve re-exports across configured source graphs ([#22](https://github.com/arxlang/doukimd/issues/22)) ([63c2727](https://github.com/arxlang/doukimd/commit/63c2727c40aef043459b0c269195600f53cf2440))

## [1.4.6](https://github.com/arxlang/doukimd/compare/1.4.5...1.4.6) (2026-11-20)


### Bug Fixes

* **api:** inherit annotations for value-only overrides ([#21](https://github.com/arxlang/doukimd/issues/21)) ([f9a840f](https://github.com/arxlang/doukimd/commit/f9a840fac804c6e833fb988e615c65ad21064bd0))

## [1.4.5](https://github.com/arxlang/doukimd/compare/1.4.4...1.4.5) (2026-11-20)


### Bug Fixes

* **api:** enrich inherited class field annotations ([#20](https://github.com/arxlang/doukimd/issues/20)) ([b1c2477](https://github.com/arxlang/doukimd/commit/b1c2477ed38996642e9851abfc05b0d4a86405f3))

## [1.4.4](https://github.com/arxlang/doukimd/compare/1.4.3...1.4.4) (2026-11-20)


### Bug Fixes

* **api:** enrich annotated module attributes ([#19](https://github.com/arxlang/doukimd/issues/19)) ([9705542](https://github.com/arxlang/doukimd/commit/97055420d8e2245e39df80aab2d73ce9f1f0c705))

## [1.4.3](https://github.com/arxlang/doukimd/compare/1.4.2...1.4.3) (2026-11-20)


### Bug Fixes

* Remove support for Python 3.10 ([#18](https://github.com/arxlang/doukimd/issues/18)) ([57427a5](https://github.com/arxlang/doukimd/commit/57427a5ee25fb43363c59b64032ba73a2977eafe))

## [1.4.2](https://github.com/arxlang/doukimd/compare/1.4.1...1.4.2) (2026-11-02)


### Bug Fixes

* cache API navigation fragments and pin Douki 0.13.0 ([#16](https://github.com/arxlang/doukimd/issues/16)) ([12f31db](https://github.com/arxlang/doukimd/commit/12f31dbe1784eb22650654ceca8e857615a68fe9))

## [1.4.1](https://github.com/arxlang/doukimd/compare/1.4.0...1.4.1) (2026-10-30)


### Bug Fixes

* preserve annotations for Python 3.14 dispatch ([#15](https://github.com/arxlang/doukimd/issues/15)) ([a74281a](https://github.com/arxlang/doukimd/commit/a74281adf353a0b4cb63c594bd0be53baa80d70f))


### Performance Improvements

* reuse validated indexes and prepared navigation ([#14](https://github.com/arxlang/doukimd/issues/14)) ([9970cdb](https://github.com/arxlang/doukimd/commit/9970cdbe66fc94b971b0e3319a8006ec76acd1a9))

# [1.4.0](https://github.com/arxlang/doukimd/compare/1.3.0...1.4.0) (2026-10-30)


### Features

* use a stable module accordion for API navigation ([#13](https://github.com/arxlang/doukimd/issues/13)) ([fb57719](https://github.com/arxlang/doukimd/commit/fb5771977b7d36a93e4c49511cf8c76e248a41cf))

# [1.3.0](https://github.com/arxlang/doukimd/compare/1.2.0...1.3.0) (2026-10-30)


### Features

* show contextual API sections instead of declaration trees ([#12](https://github.com/arxlang/doukimd/issues/12)) ([54c63cb](https://github.com/arxlang/doukimd/commit/54c63cbb230e6cca6dff20c7dad1989a8df377ff))

# [1.2.0](https://github.com/arxlang/doukimd/compare/1.1.1...1.2.0) (2026-10-30)


### Features

* replace sidebar trees with full-width accordion groups ([#11](https://github.com/arxlang/doukimd/issues/11)) ([75cde6f](https://github.com/arxlang/doukimd/commit/75cde6f6b187b4e59214a634e9720cd131352bbc))

## [1.1.1](https://github.com/arxlang/doukimd/compare/1.1.0...1.1.1) (2026-10-30)


### Bug Fixes

* rebuild and publish docs after package releases ([#9](https://github.com/arxlang/doukimd/issues/9)) ([c45c26d](https://github.com/arxlang/doukimd/commit/c45c26de685122c6ee379da8c1a95f29e65bf79d))
* remove the duplicate floating API menu ([#10](https://github.com/arxlang/doukimd/issues/10)) ([5196076](https://github.com/arxlang/doukimd/commit/5196076738f117f0d4d095931a0627cbd13107a5))

# [1.1.0](https://github.com/arxlang/doukimd/compare/1.0.0...1.1.0) (2026-10-30)


### Features

* render saved notebooks and add local documentation search ([#8](https://github.com/arxlang/doukimd/issues/8)) ([d9b25f9](https://github.com/arxlang/doukimd/commit/d9b25f98eaa0fab832c26d5b3b408f968ef586cd))

# 1.0.0 (2026-10-30)


### Bug Fixes

* publish documentation to gh-pages on manual runs ([#2](https://github.com/arxlang/doukimd/issues/2)) ([061ef73](https://github.com/arxlang/doukimd/commit/061ef73dc7cd6aaf000064df8e4b9340729c44be)), closes [#pages](https://github.com/arxlang/doukimd/issues/pages)


### Features

* add Bootstrap styling and reader color modes ([#4](https://github.com/arxlang/doukimd/issues/4)) ([2193bde](https://github.com/arxlang/doukimd/commit/2193bde86e82731a65a8e1ae4d61dd1a539b64b5))
* add five configurable color palettes ([#5](https://github.com/arxlang/doukimd/issues/5)) ([4b3700e](https://github.com/arxlang/doukimd/commit/4b3700ebaf4fca0c53fbe5782d191384f8366103))
* add project navigation, page layouts, and branding ([#7](https://github.com/arxlang/doukimd/issues/7)) ([812c5e5](https://github.com/arxlang/doukimd/commit/812c5e5f40683f4bd76126b6df9492606d9f00a8))
* bootstrap DoukiMD documentation engine ([#1](https://github.com/arxlang/doukimd/issues/1)) ([ee868e1](https://github.com/arxlang/doukimd/commit/ee868e138ccca0a5f6a04b5823ef01f5b12ac63e))
* collect public Python APIs and select sources per page ([#6](https://github.com/arxlang/doukimd/issues/6)) ([6f5d439](https://github.com/arxlang/doukimd/commit/6f5d4398c3fc5c63d38a9c47ad2021d25e3aa7c8))
* gather generated references under API Docs ([#3](https://github.com/arxlang/doukimd/issues/3)) ([5436bdf](https://github.com/arxlang/doukimd/commit/5436bdfe48b6060e92f01756f7039afc208f4563))

# Release Notes

Release notes are maintained by semantic-release.
