Imports System
Imports System.Text
Imports System.Runtime.InteropServices

Imports DHDK_UINT = System.UIntPtr

Imports DHDK_SHOW_HANDLE = System.UIntPtr
Imports DHDK_SCENE_HANDLE = System.UIntPtr
Imports DHDK_DEVICE_HANDLE = System.UIntPtr
Imports DHDK_TIME_TRIGGER_HANDLE = System.UIntPtr

Namespace LsHardDevKit
    Public Class Show
        Private _hShow As DHDK_SHOW_HANDLE

        Public Sub New(ByRef hShow As DHDK_SHOW_HANDLE)
            _hShow = hShow
        End Sub

        Public Function getHandle() As DHDK_SHOW_HANDLE
            Return _hShow
        End Function

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_deleteShow@4", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_deleteShow(ByVal hShow As DHDK_SHOW_HANDLE) As Boolean
        End Function

        Public Function deleteShow() As Boolean

            For cnt As Integer = 0 To sceneCount() - 1 Step 1
                getSceneFromCounter(cnt, True).deleteAllSteps()
                deleteScene(cnt)
            Next

            Return DHDK_deleteShow(_hShow)
        End Function

        Public Function addScene() As String
            Dim scene As Scenes = New Scenes(_hShow)
            scene.createStep(_hShow)
            Return getEnglishNameForSceneCounter(DHDK_getSceneCount(_hShow) - 1)
        End Function

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_deleteCsaScene@8", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_deleteCsaScene(ByVal hShow As DHDK_SHOW_HANDLE, aIndex As DHDK_UINT) As Boolean
        End Function

        Public Function deleteScene(ByVal aIndex As DHDK_UINT) As Boolean
            Return DHDK_deleteCsaScene(_hShow, aIndex)
        End Function

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getEnglishNameForSceneCounter@16", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getEnglishNameForSceneCounter(ByVal hShow As DHDK_SHOW_HANDLE, ByVal aIndex As DHDK_UINT, ByVal lpSceneName As StringBuilder, ByVal size As DHDK_UINT) As DHDK_SCENE_HANDLE
        End Function

        Public Function getEnglishNameForSceneCounter(ByVal aIndex As DHDK_UINT)

            Dim sceneName As String = "Nouvelle Scène"
            Dim sbSceneName As New StringBuilder(128)
            If (DHDK_getEnglishNameForSceneCounter(_hShow, aIndex, sbSceneName, New UIntPtr(Convert.ToUInt32(sbSceneName.Capacity)))) Then
                sceneName = sbSceneName.ToString()
            End If
            Return sceneName
        End Function

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getSceneCount@4", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getSceneCount(ByVal hShow As DHDK_SHOW_HANDLE) As DHDK_UINT
        End Function

        Public Function sceneCount() As Integer
            Return DHDK_getSceneCount(_hShow)
        End Function

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getScene@8", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getScene(ByVal hShow As DHDK_SHOW_HANDLE, ByVal aIndex As DHDK_UINT) As DHDK_SCENE_HANDLE
        End Function

        Public Function getScene(ByVal aSceneIndex As DHDK_UINT) As Scenes
            Return New Scenes(DHDK_getScene(_hShow, aSceneIndex))
        End Function

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getSceneFromCounter@8", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getSceneFromCounter(ByVal hShow As DHDK_SHOW_HANDLE, ByVal aCounter As DHDK_UINT) As DHDK_SCENE_HANDLE
        End Function

        Public Function getSceneFromCounter(ByVal aCounter As DHDK_UINT, Optional ByVal scene As Boolean = False) As Scenes
            Return New Scenes(DHDK_getSceneFromCounter(_hShow, aCounter), scene)
        End Function

        Public Sub addStep(ByVal aSceneIndex As Integer, Optional ByVal scene As Boolean = False)
            getSceneFromCounter(aSceneIndex, scene).createStep(_hShow)
        End Sub

        Public Function deleteStep(ByVal aSceneIndex As DHDK_UINT, ByVal aStepIndex As DHDK_UINT) As Boolean
            Return getSceneFromCounter(aSceneIndex, True).deleteStep(aStepIndex)
        End Function

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_hasFadeTransitionChannel@8", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_hasFadeTransitionChannel(ByVal hShow As DHDK_SHOW_HANDLE, ByVal aIndex As DHDK_UINT) As Boolean
        End Function

        Public Function hasFadeTransitionChannel(ByVal aIndex As DHDK_UINT) As Boolean
            Return DHDK_hasFadeTransitionChannel(_hShow, aIndex)
        End Function

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_setFadeTransitionChannel@12", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_setFadeTransitionChannel(ByVal hShow As DHDK_SHOW_HANDLE, ByVal aIndex As DHDK_UINT, ByVal aFade As Boolean) As Boolean
        End Function

        Public Function setFadeTransitionChannel(ByVal aIndex As DHDK_UINT, ByVal aFade As Boolean) As Boolean
            Return DHDK_setFadeTransitionChannel(_hShow, aIndex, aFade)
        End Function

    End Class
End Namespace