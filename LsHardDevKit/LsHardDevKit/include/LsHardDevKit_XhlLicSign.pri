#####################################################
#               SIGN Generate .xhllic
#################################################"


win*{
    TARGET_EXT = ".exe"
}

isEmpty( DESTDIR ){
    macx*{
        FULL_PATH_TARGET =  $$OUT_PWD"/"$${TARGET}.app/Contents/MacOS/$$TARGET
    }else:win*{
        CONFIG(debug, debug|release) {
            FULL_PATH_TARGET =  $${OUT_PWD}"/debug/"$$TARGET$$TARGET_EXT
        } else {
            FULL_PATH_TARGET =  $${OUT_PWD}"/release/"$$TARGET$$TARGET_EXT
        }
    } else {
        message("WARNING!!! default path")
        FULL_PATH_TARGET =  $${OUT_PWD}"/"$$TARGET$$TARGET_EXT
    }
}else{
    macx*{
        FULL_PATH_TARGET =  $${DESTDIR}"/"$${TARGET}".app/Contents/MacOS/"$$TARGET
    }else:win*{
       FULL_PATH_TARGET =  $${DESTDIR}"/"$$TARGET$$TARGET_EXT
    } else {
        message("WARNING!!! default path")
        FULL_PATH_TARGET =  $${DESTDIR}"/"$$TARGET$$TARGET_EXT
    }
}


SignTarget.target = $$FULL_PATH_TARGET.XhlLic
SignTarget.depends = $$FULL_PATH_TARGET


message("FULL_PATH_TARGET= " $$FULL_PATH_TARGET)

SIGN_XLIC_ARG = "-v" # for verbose to help debuging
#SIGN_XLIC_ARG = ""

!isEmpty(XhlLicLogin){
   SIGN_XLIC_ARG += -l$${XhlLicLogin}
}

!isEmpty(XhlLicPassword){
   SIGN_XLIC_ARG += -p$${XhlLicPassword}
}


SIGN_XLIC_ARG +=  -s$${OemName} -f"$$FULL_PATH_TARGET"

message($$SIGN_XLIC_ARG)


contains(QMAKE_HOST.os,Windows){
    SignTarget.commands = $$DHDK_PATH/XhllicSign/win32/XhllicSign $$SIGN_XLIC_ARG  $$escape_expand(\n\t)
}else:contains(QMAKE_HOST.os,Linux){
    contains(QMAKE_HOST.arch, x86_64):{
        SignTarget.commands = $$DHDK_PATH/XhllicSign/linux64/XhllicSign $$SIGN_XLIC_ARG  $$escape_expand(\n\t)
    } else {
        SignTarget.commands = $$DHDK_PATH/XhllicSign/linux32/XhllicSign $$SIGN_XLIC_ARG  $$escape_expand(\n\t)
    }
}else:contains(QMAKE_HOST.os,Darwin){
    SignTarget.commands = $$DHDK_PATH/XhllicSign/macosx/XhllicSign $$SIGN_XLIC_ARG  $$escape_expand(\n\t)
} else {
    message($$QMAKE_HOST.os)
    error("no build host found")
}


QMAKE_POST_LINK += $$SignTarget.commands
