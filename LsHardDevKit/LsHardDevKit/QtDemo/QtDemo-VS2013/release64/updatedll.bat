REM set the default devloper path in not defined
IF NOT DEFINED QTDIR SET QTDIR="C:\Qt\5.7\msvc2013_64\bin"

xcopy ..\..\..\bin\win64\LsHardDevKit.dll       . /Y
xcopy ..\..\..\assets			        . /Y
xcopy %QTDIR%\Qt5Core.dll                       . /Y 
xcopy %QTDIR%\Qt5Gui.dll                        . /Y 
xcopy %QTDIR%\Qt5Widgets.dll                    . /Y 