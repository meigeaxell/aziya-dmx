#-------------------------------------------------
#
# Project created by QtCreator 2014-04-02T09:58:14
#
#-------------------------------------------------

QT       =

TARGET = CppDemo
TEMPLATE = app


SOURCES += \
    ../Sources/main.cpp




CONFIG += c++11





################################################
#       Plateforme
################################################
BIN_DIR = $$PWD/../../bin/


win32{
    PLATEFORM = win32
}



#linux specific
#find the good target architecture accoring mkspec used to compile XHL
#you may nedd to set by yourself QMAKE_HOST.arch
linux-g++:QMAKE_TARGET.arch = $$QMAKE_HOST.arch
linux-g++-32:QMAKE_TARGET.arch = x86
linux-g++-64:QMAKE_TARGET.arch = x86_64


linux-*{

    DEFINES +=OS_LINUX

    #QMAKE_CXXFLAGS += -std=c++0x

    contains(QMAKE_TARGET.arch, x86_64):{
        message( "linux 64bits platform" )
            PLATEFORM = linux64
    }else:contains(QMAKE_TARGET.arch, x86):{
        message( "linux 32bits platform" )
            PLATEFORM = linux32

    }else{
        error("Don't Know if 32 bit or 64 bits compilation!")
    }
}


#mac specific
macx{
    PLATEFORM = macx
}


DESTDIR = $$BIN_DIR$$PLATEFORM

##################################################
#      ADD HARDWARE LIBRAIRIE CONFIGURATION      #
##################################################

DHDK_PATH = $$PWD/../..
include($$DHDK_PATH/include/LsHardDevKit.pri)

################################################
#                 XHLLIC                       #
################################################
#HERE CHANGE OemName WITH YOUR SOFTWARE NAME !
#ALSO, YOU HAVE to indicate 'XhlLicLogin' and 'XhlLicPassword' to the XhlLic. There 2 way to do that
#Option 1
#Environnement variable like so : export XhlLicLogin=<yourLogin>;export XhlLicPassword=<yourPassword> or directly in Qt Project panel
#Option 2
#you can direclty put Flag when executing the XhlLic binary. like so : path/to/XhllicSign -l<yourLogin> -p<yourPassword>. You can view this in LsHardDevKit_XhlLicSign.pri file
OemName = QtDemo

#XhlLicLogin = raph.wellekens@telenet.be
#XhlLicPassword = 2830
#OemName = FreeStyler



include($$DHDK_PATH/include/LsHardDevKit_XhlLicSign.pri)
