

INCLUDEPATH += $$DHDK_PATH/include

CONFIG( debug, debug|release ) {
    DEFINES+=DHDK_DEBUG
} else {
    DEFINES+=DHDK_RELEASE
}



#DESTDIR is not necessarily defined
isEmpty( DESTDIR ){
    PACKAGE_DEST_DIR = $$OUT_PWD
}else{
    PACKAGE_DEST_DIR = $$DESTDIR
}


#find libPath according to platform
win32{
    message( "DHDK: use win32bits platform" )
    CONFIG( debug, debug|release ) {
        message( "DHDK: use debug version" )
        DHDK_LIB_PATH = $$DHDK_PATH/lib/debug/win32
    } else {
        message( "DHDK: use release version" )
        DHDK_LIB_PATH = $$DHDK_PATH/lib/release/win32
    }
}


android{
    message( "DHDK: use android platform" )
    CONFIG( debug, debug|release ) {
        message( "DHDK: use debug version" )
        DHDK_LIB_PATH = $$DHDK_PATH/lib/debug/android
    } else {
        message( "DHDK: use release version" )
        DHDK_LIB_PATH = $$DHDK_PATH/lib/release/android
    }
}


linux-g++:QMAKE_TARGET.arch = $$QMAKE_HOST.arch
linux-g++-32:QMAKE_TARGET.arch = x86
linux-g++-64:QMAKE_TARGET.arch = x86_64

linux-*{

    contains(QMAKE_TARGET.arch, x86_64):{
        PLATFORM = linux64
    }else:contains(QMAKE_TARGET.arch, x86):{
        PLATFORM = linux32
    }else{
        error("Don't know if 32 bits or 64 bits compilation!")
    }

}#linux-*{


macx{
    PLATFORM = macx

    !c++11{
        error("LsDevKit build with c++11, you need to enable c++ 11 on MacOS")
    }

}




DHDK_LIB_PATH = $$DHDK_PATH/bin/$$PLATFORM/

message("DHDK: Path: "$$DHDK_LIB_PATH)

###################################### LINK ##############################################

linux-*{
    LIBS+= -lusb-1.0
}

macx{

    LIBS += -F$$DHDK_LIB_PATH
    CONFIG( debug, debug|release ) {
        FRAMEWORK = LsHardDevKitd
    } else {
        FRAMEWORK = LsHardDevKit
    }

    LIBS += -framework $$FRAMEWORK

    contains(TEMPLATE, lib) {
        MAC_BIN = $$join(TARGET,,"$$PACKAGE_DEST_DIR/lib","$$(TARGET).dylib")
    }
    contains(TEMPLATE, app) {
        MAC_BIN = $$PACKAGE_DEST_DIR"/"$${TARGET}.app/Contents/MacOS/$$TARGET
    }

    #deployment of framework
    contains(TEMPLATE, app) {
            DHDKDylibFiles.files = $$DHDK_LIB_PATH/$${FRAMEWORK}.framework/Versions/1/$$FRAMEWORK
            DHDKDylibFiles.path = Contents/Frameworks
            QMAKE_BUNDLE_DATA += DHDKDylibFiles

            QMAKE_POST_LINK += $$quote(install_name_tool -change "$${FRAMEWORK}.framework/Versions/1/$${FRAMEWORK}" "@executable_path/../Frameworks/$${FRAMEWORK}" $$MAC_BIN $$escape_expand(\\n\\t))
    }

    #path for libusb when installed with macPort
    LIBS += -L/opt/local/lib/

    #path for libusb when compiled manually
    #LIBS += -L/usr/local/lib/



    #LIBS+= -lusb-1.0.0

}else{

    LIBS += -L.
    LIBS += -L$$DHDK_LIB_PATH
    CONFIG( debug, debug|release ) {
        LIBS += -lLsHardDevKitd
    } else {
        LIBS += -lLsHardDevKit
    }
}
