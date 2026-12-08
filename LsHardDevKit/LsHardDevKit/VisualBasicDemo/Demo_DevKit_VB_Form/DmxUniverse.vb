Imports System
Imports System.Runtime.InteropServices

Imports DHDK_UINT = System.UIntPtr

Imports DHDK_DEVICE_HANDLE = System.UIntPtr
Imports DHDK_DMX_UNIVERSE_HANDLE = System.UIntPtr

Namespace LsHardDevKit
    Public Class DmxUniverse
        Private _hDmxUniverse As DHDK_DMX_UNIVERSE_HANDLE

        <Flags> Public Enum WorkingMode
            DmxOut = 1
            DmxIn = 2
        End Enum

        Public Sub New(ByRef aDmxUniverseHandle As DHDK_DMX_UNIVERSE_HANDLE)
            _hDmxUniverse = aDmxUniverseHandle
        End Sub

        'Give support of Dmx universe has bitfield
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getDmxUniverseFeatures@4", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getDmxUniverseFeatures(ByVal hDmxUniverse As DHDK_DMX_UNIVERSE_HANDLE) As UIntPtr
        End Function

        Public Function getSupportedFeatures() As WorkingMode
            Return DHDK_getDmxUniverseFeatures(_hDmxUniverse)
        End Function

        'Configure DMX universe as Input OR Output
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_configureDmxUniverse@8", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_configureDmxUniverse(ByVal hDmxUniverse As DHDK_DMX_UNIVERSE_HANDLE, ByVal mode As WorkingMode) As Boolean
        End Function

        Public Function configureAs(ByVal aWorkingMode As WorkingMode) As Boolean
            Return DHDK_configureDmxUniverse(_hDmxUniverse, aWorkingMode)
        End Function

        'Send DMX
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_sendDmx@12", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_sendDmx(ByVal hDmxUniverse As DHDK_DMX_UNIVERSE_HANDLE, ByVal dmxBuffer() As Byte, ByVal size As DHDK_UINT) As Boolean
        End Function

        Public Function sendDmx(ByRef dmxBuffer() As Byte) As Boolean
            Return DHDK_sendDmx(_hDmxUniverse, dmxBuffer, New UIntPtr(Convert.ToUInt32(dmxBuffer.Length)))
        End Function

        'Receive DMX
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_receiveDmx@12", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_receiveDmx(ByVal hDmxUniverse As DHDK_DMX_UNIVERSE_HANDLE, ByVal dmxBuffer As IntPtr, ByVal size As DHDK_UINT) As Boolean
        End Function

        Public Function receiveDmx(ByRef dmxBuffer() As Byte) As Boolean
            Dim unmanagedBuffer As IntPtr = Marshal.AllocHGlobal(dmxBuffer.Length)
            Dim result As Boolean = DHDK_receiveDmx(_hDmxUniverse, unmanagedBuffer, New UIntPtr(Convert.ToUInt32(dmxBuffer.Length)))
            Marshal.Copy(unmanagedBuffer, dmxBuffer, 0, dmxBuffer.Length)

            Return result
        End Function

    End Class
End Namespace