vcpkg_from_github(
    OUT_SOURCE_PATH SOURCE_PATH
    REPO falcon-autotuning/falcon-dsl
    REF v${VERSION}
    SHA512 29b9f6cf50e3cedaf6c049695ebd7d6598cce662fc9b02bbd87043cba342082734265488115937763720397fdef85bd34d3acb3d7f542d849023f7e538bc79dd
)
vcpkg_cmake_configure(
    SOURCE_PATH "${SOURCE_PATH}"
    OPTIONS -DBUILD_TESTS=OFF
)
vcpkg_cmake_install()
vcpkg_cmake_config_fixup()

# falcon-dsl installs the falcon-run / falcon-test CLIs into bin/. vcpkg expects a
# library port to keep executables under tools/<port>/, so move them there; this is
# what puts the DSL toolchain inside vcpkg_installed instead of /opt/falcon.
vcpkg_copy_tools(TOOL_NAMES falcon-run falcon-test AUTO_CLEAN)

file(INSTALL "${SOURCE_PATH}/LICENSE"
     DESTINATION "${CURRENT_PACKAGES_DIR}/share/${PORT}"
     RENAME copyright)
vcpkg_copy_pdbs()
