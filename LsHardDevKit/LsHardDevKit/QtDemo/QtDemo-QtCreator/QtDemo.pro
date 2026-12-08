#-------------------------------------------------
#
# Project created by QtCreator 2014-04-02T09:58:14
#
#-------------------------------------------------

QT       += core gui

greaterThan(QT_MAJOR_VERSION, 4): QT += widgets

TARGET = QtDemo
TEMPLATE = app


SOURCES += \
    ../Sources/main.cpp\
    ../Sources/mainwindow.cpp \
    ../Sources/timetrigger.cpp

HEADERS  += \
    ../Sources/mainwindow.h \
    ../Sources/timetrigger.h

FORMS    += \
    ../Sources/mainwindow.ui \
    ../Sources/timetrigger.ui

CONFIG += c++11





################################################
#       Platform
################################################
BIN_DIR = $$PWD/../../bin/


win32{
    PLATFORM = win32
}



#linux specific
#find the good target architecture accoring to mkspec used to compile XHL
#you may nedd to set by yourself QMAKE_HOST.arch
linux-g++:QMAKE_TARGET.arch = $$QMAKE_HOST.arch
linux-g++-32:QMAKE_TARGET.arch = x86
linux-g++-64:QMAKE_TARGET.arch = x86_64


linux-*{

    DEFINES +=OS_LINUX

    #QMAKE_CXXFLAGS += -std=c++0x

    contains(QMAKE_TARGET.arch, x86_64):{
        message( "linux 64bits platform" )
            PLATFORM = linux64
    }else:contains(QMAKE_TARGET.arch, x86):{
        message( "linux 32bits platform" )
            PLATFORM = linux32

    }else{
        error("Don't know if 32 bits or 64 bits build!")
    }
}


#mac specific
macx{
    PLATFORM = macx
}


DESTDIR = $$BIN_DIR$$PLATFORM

##################################################
#      ADD HARDWARE LIBRARY CONFIGURATION        #
##################################################

DHDK_PATH = $$PWD/../..
include($$DHDK_PATH/include/LsHardDevKit.pri)

################################################
#                 XHLLIC                       #
################################################
#HERE CHANGE OemName WITH YOUR SOFTWARE NAME !
#ALSO, YOU HAVE to indicate 'XhlLicLogin' and 'XhlLicPassword' to the XhlLic. There is 2 ways to do that
#Option 1
#Environment variable like so : export XhlLicLogin=<yourLogin>;export XhlLicPassword=<yourPassword> or directly in Qt Project panel
#Option 2
#you can direclty put Flag when executing the XhlLic binary. like so : path/to/XhllicSign -l<yourLogin> -p<yourPassword>. You can view this in LsHardDevKit_XhlLicSign.pri file
OemName = QtDemo


include($$DHDK_PATH/include/LsHardDevKit_XhlLicSign.pri)
