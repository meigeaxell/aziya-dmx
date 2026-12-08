Imports System
Imports System.Text
Imports System.Runtime.InteropServices

Imports DHDK_UINT = System.UIntPtr

Imports DHDK_SHOW_HANDLE = System.UIntPtr
Imports DHDK_SCENE_HANDLE = System.UIntPtr
Imports DHDK_STEP_HANDLE = System.UIntPtr
Imports DHDK_TIME_TRIGGER_HANDLE = System.UIntPtr

Namespace LsHardDevKit
    Public Class Scenes
        Private _hScene As DHDK_SCENE_HANDLE

        Public Sub New(ByVal hShow As DHDK_SHOW_HANDLE, Optional ByVal scene As Boolean = False)
            If (Not scene) Then
                _hScene = createScene(hShow)
            Else
                _hScene = hShow
            End If
        End Sub

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_createCsaScene@4", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_createCsaScene(ByVal hShow As DHDK_SHOW_HANDLE) As DHDK_SCENE_HANDLE
        End Function

        Public Function createScene(ByVal hShow As DHDK_SHOW_HANDLE) As DHDK_SCENE_HANDLE
            Return DHDK_createCsaScene(hShow)
        End Function

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_createCsaStep@8", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_createCsaStep(ByVal hShow As DHDK_SHOW_HANDLE, ByVal scene As DHDK_SCENE_HANDLE) As DHDK_SCENE_HANDLE
        End Function

        Public Function createStep(ByVal hShow As DHDK_SHOW_HANDLE) As DHDK_STEP_HANDLE
            Return DHDK_createCsaStep(hShow, _hScene)
        End Function

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_deleteCsaStep@8", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_deleteCsaStep(ByVal aIndex As DHDK_UINT, ByVal hScene As DHDK_SCENE_HANDLE) As Boolean
        End Function

        Public Function deleteStep(ByVal aIndex As DHDK_UINT) As Boolean
            Return DHDK_deleteCsaStep(aIndex, _hScene)
        End Function

        Public Sub deleteAllSteps()
            For cnt As Integer = 0 To getCountSteps() - 1 Step 1
                deleteStep(0)
            Next
        End Sub

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getCountStep@4", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getCountStep(ByVal hScene As DHDK_SCENE_HANDLE) As DHDK_UINT
        End Function

        Public Function getCountSteps() As DHDK_UINT
            Return DHDK_getCountStep(_hScene)
        End Function

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getStep@8", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getStep(ByVal aIndex As DHDK_UINT, ByVal hScene As DHDK_SCENE_HANDLE) As DHDK_STEP_HANDLE
        End Function

        Public Function getStep(ByVal aIndex As Integer) As Steps
            Return New Steps(DHDK_getStep(aIndex, _hScene))
        End Function

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getAddressTrigger@4", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getAddressTrigger(ByVal hScene As DHDK_SCENE_HANDLE) As DHDK_UINT
        End Function

        Public Function getAddressTrigger() As Integer
            Return DHDK_getAddressTrigger(_hScene).ToUInt32()
        End Function

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_setTriggerAddressToScene@8", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_setTriggerAddressToScene(ByVal hScene As DHDK_SCENE_HANDLE, ByVal address As DHDK_UINT) As Boolean
        End Function

        Public Function setTriggerAddress(ByVal address As DHDK_UINT) As Boolean
            Return DHDK_setTriggerAddressToScene(_hScene, address)
        End Function

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_addTriggerPortToScene@8", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_addTriggerPortToScene(ByVal hScene As DHDK_SCENE_HANDLE, ByVal port As DHDK_UINT) As Boolean
        End Function

        Public Function addTriggerPort(ByVal port As DHDK_UINT) As Boolean
            Return DHDK_addTriggerPortToScene(_hScene, port)
        End Function

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getCountTimeTrigger@4", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getCountTimeTrigger(ByVal hScene As DHDK_SCENE_HANDLE) As DHDK_UINT
        End Function

        Public Function getCountTimeTrigger() As Integer
            Return DHDK_getCountTimeTrigger(_hScene).ToUInt32()
        End Function

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getTimeTriggerDescription@12", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getTimeTriggerDescription(ByVal hTimeTrigger As DHDK_TIME_TRIGGER_HANDLE, ByVal timeTriggerString As StringBuilder, ByVal size As DHDK_UINT) As Boolean
        End Function

        Public Function getTimeTriggerDescription(ByVal hTimeTrigger As DHDK_TIME_TRIGGER_HANDLE, ByRef sbNameTimeTrigger As StringBuilder) As Boolean
            Return DHDK_getTimeTriggerDescription(hTimeTrigger, sbNameTimeTrigger, New UIntPtr(Convert.ToUInt32(sbNameTimeTrigger.Capacity)))
        End Function

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getTimeTrigger@8", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getTimeTrigger(ByVal aIndex As DHDK_UINT, ByVal hScene As DHDK_SCENE_HANDLE) As DHDK_TIME_TRIGGER_HANDLE
        End Function

        Public Function getTimeTrigger(ByVal aIndex As DHDK_UINT) As DHDK_TIME_TRIGGER_HANDLE
            Return DHDK_getTimeTrigger(aIndex, _hScene)
        End Function

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_addTimeTrigger@12", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_addTimeTrigger(ByVal hShow As DHDK_SHOW_HANDLE, ByVal hScene As DHDK_SCENE_HANDLE, ByVal hTimeTrigger As DHDK_TIME_TRIGGER_HANDLE) As Boolean
        End Function

        Public Function addTimeTrigger(ByVal hShow As DHDK_SHOW_HANDLE, ByVal hTimeTrigger As DHDK_TIME_TRIGGER_HANDLE) As Boolean
            Return DHDK_addTimeTrigger(hShow, _hScene, hTimeTrigger)
        End Function

    End Class
End Namespace
