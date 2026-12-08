REM set the default devloper path in not defined
IF NOT DEFINED QTDIR SET QTDIR="C:\Qt\5.7\msvc2013_64\bin"

xcopy ..\..\..\..\bin\win64\LsHardDevKit.dll       .\amd64 /Y
xcopy ..\..\..\..\bin\win32\LsHardDevKit.dll       .\x86   /Y
xcopy ..\..\..\..\assets			        .  /Y