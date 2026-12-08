Imports System
Imports System.Runtime.InteropServices

Imports DHDK_UINT = System.UIntPtr

Imports DHDK_STEP_HANDLE = System.UIntPtr

Namespace LsHardDevKit
    Public Class Steps
        Private _hStep As DHDK_STEP_HANDLE

        Public Sub New(ByVal hStep As DHDK_STEP_HANDLE)
            _hStep = hStep
        End Sub

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_ChannelsCount@4", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_ChannelsCount(ByVal hStep As DHDK_STEP_HANDLE) As DHDK_UINT
        End Function

        Public Function ChannelsCount() As Integer
            Return DHDK_ChannelsCount(_hStep).ToUInt32()
        End Function

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getValueChannel@8", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getValueChannel(ByVal aIndex As DHDK_UINT, ByVal hStep As DHDK_STEP_HANDLE) As DHDK_UINT
        End Function

        Public Function Value(ByVal aIndex As Integer) As Byte
            Return DHDK_getValueChannel(aIndex, _hStep)
        End Function

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_setValueChannel@12", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_setValueChannel(ByVal aIndex As DHDK_UINT, ByVal aValue As Byte, ByVal hStep As DHDK_STEP_HANDLE) As Boolean
        End Function

        Public Function setValue(ByVal aIndex As Integer, ByVal value As Byte) As Boolean
            Return DHDK_setValueChannel(aIndex, value, _hStep)
        End Function

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getFadeTime@4", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getFadeTime(ByVal hStep As DHDK_STEP_HANDLE) As DHDK_UINT
        End Function

        Public Function getFadeTime() As Integer
            Return DHDK_getFadeTime(_hStep).ToUInt32()
        End Function

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_setFadeTime@8", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_setFadeTime(ByVal hStep As DHDK_STEP_HANDLE, ByVal fadeTime As DHDK_UINT) As Boolean
        End Function

        Public Function setFadeTime(ByVal fadeTime As DHDK_UINT) As Boolean
            Return DHDK_setFadeTime(_hStep, fadeTime)
        End Function

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getHoldTime@4", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getHoldTime(ByVal hStep As DHDK_STEP_HANDLE) As DHDK_UINT
        End Function

        Public Function getHoldTime() As Integer
            Return DHDK_getHoldTime(_hStep).ToUInt32()
        End Function

        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_setHoldTime@8", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_setHoldTime(ByVal hStep As DHDK_STEP_HANDLE, ByVal holdTime As DHDK_UINT) As Boolean
        End Function

        Public Function setHoldTime(ByVal holdTime As DHDK_UINT) As Boolean
            Return DHDK_setHoldTime(_hStep, holdTime)
        End Function

    End Class
End Namespace
