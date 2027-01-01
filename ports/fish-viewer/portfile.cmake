vcpkg_from_github(
    OUT_SOURCE_PATH SOURCE_PATH
    REPO falcon-autotuning/fish-viewer
    REF v${VERSION}
    SHA512 2c882dbdd087122be5c2b086226b9fb07f96d4f9c485d0973717fe642021f747a5b80644e077da7ff3f26cbfb5738d944b963f092dfbd4fad4af1dfc2a2d85e1
)

vcpkg_cmake_configure(
    SOURCE_PATH "${SOURCE_PATH}"
    OPTIONS
            -DFISH_VIEWER_BUILD_ADAPTER=ON
            -DBUILD_TESTS=OFF
            -DENABLE_PCH=OFF
)
vcpkg_cmake_install()
vcpkg_cmake_config_fixup(
    PACKAGE_NAME fish-backend
    CONFIG_PATH share/fish-backend
)
file(INSTALL "${SOURCE_PATH}/LICENSE"
     DESTINATION "${CURRENT_PACKAGES_DIR}/share/${PORT}"
     RENAME copyright)
vcpkg_copy_pdbs()
