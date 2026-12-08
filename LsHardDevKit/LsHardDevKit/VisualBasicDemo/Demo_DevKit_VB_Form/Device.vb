Imports System
Imports System.Text
Imports System.Runtime.InteropServices

Imports DHDK_UINT = System.UIntPtr

Imports DHDK_SHOW_HANDLE = System.UIntPtr
Imports DHDK_DEVICE_HANDLE = System.UIntPtr
Imports DHDK_DMX_UNIVERSE_HANDLE = System.UIntPtr

Namespace LsHardDevKit
    Public Class Device

        Public ReadOnly DHDK_INVALIDE_HANDLE As DHDK_UINT = UIntPtr.Subtract(UIntPtr.Zero, 1)

        Private _hDevice As DHDK_DEVICE_HANDLE

        Public Sub New(ByRef hDevice As DHDK_DEVICE_HANDLE)
            _hDevice = hDevice
        End Sub

        'Open the communication with the device
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_openDevice@4", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_openDevice(ByVal hDevice As DHDK_DEVICE_HANDLE) As Boolean
        End Function

        Public Function openDevice() As Boolean
            Return DHDK_openDevice(_hDevice)
        End Function

        'Close the device communication
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_closeDevice@4", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_closeDevice(ByVal hDevice As DHDK_DEVICE_HANDLE) As Boolean
        End Function

        Public Sub close()
            DHDK_closeDevice(_hDevice)
        End Sub

        'Return the name of the type of the device
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getDeviceTypeName@12", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getDeviceTypeName(ByVal hDevice As DHDK_DEVICE_HANDLE, ByVal lpString As StringBuilder, ByVal size As DHDK_UINT) As Boolean
        End Function

        Public Function getTypeName(ByRef aName As String) As Boolean
            Dim sb As New StringBuilder(DHDK_CONST.StringBufferSize)
            If (Not DHDK_getDeviceTypeName(_hDevice, sb, New UIntPtr(Convert.ToUInt32(sb.Capacity)))) Then
                aName = ""
                Return False
            End If

            aName = sb.ToString()
            Return True
        End Function

        'Return the name of the device
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getDeviceName@12", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getDeviceName(ByVal hDevice As DHDK_DEVICE_HANDLE, ByVal lpString As StringBuilder, ByVal size As DHDK_UINT) As Boolean
        End Function

        Public Function getName(ByRef aName As String) As Boolean
            Dim sb As New StringBuilder(DHDK_CONST.StringBufferSize)
            If (Not DHDK_getDeviceName(_hDevice, sb, New UIntPtr(Convert.ToUInt32(sb.Capacity)))) Then
                aName = ""
                Return False
            End If

            aName = sb.ToString
            Return True
        End Function

        'Return the serial number of the device
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getDeviceSerial@4", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getDeviceSerial(ByVal hDevice As DHDK_DEVICE_HANDLE) As UIntPtr
        End Function

        Public Function getSerial() As UInteger
            Return DHDK_getDeviceSerial(_hDevice).ToUInt32
        End Function

        'Return device protocol
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getDeviceProtocol@4", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getDeviceProtocol(ByVal hDevice As DHDK_DEVICE_HANDLE) As UIntPtr
        End Function

        Public Function getProtocol() As LsHardDevKit.Protocols
            Return DHDK_getDeviceProtocol(_hDevice)
        End Function

        'Return active ports as bitfield:
        '   bit 0 is set if port 1 is active
        '   bit 1,...
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getPort@4", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getPort(ByVal hDevice As DHDK_DEVICE_HANDLE) As UIntPtr
        End Function

        Public Function getPort() As UInteger
            Return DHDK_getPort(_hDevice).ToUInt32
        End Function

        'Return the number of buttons of the device
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getButtonCount@4", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getButtonCount(ByVal hDevice As DHDK_DEVICE_HANDLE) As UIntPtr
        End Function

        Public Function getButtonCount() As UInteger
            Return DHDK_getButtonCount(_hDevice).ToUInt32
        End Function

        'Return device button state
        '0 means button leave
        '1 means button pressed
        'UIntPtr_ERROR mean an error occured when reading port
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getButtonState@8", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getButtonState(ByVal hDevice As DHDK_DEVICE_HANDLE, ByVal iButton As UIntPtr) As UIntPtr
        End Function

        Public Function getButtonState(ByVal iButton As UInteger) As UInteger
            Return DHDK_getButtonState(_hDevice, New UIntPtr(iButton)).ToUInt32
        End Function

        'Return the active button name in lpString
        'True if the button is active
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getButtonName@16", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getButtonName(ByVal hDevice As DHDK_DEVICE_HANDLE, ByVal iButton As UIntPtr, ByVal lpString As StringBuilder, ByVal size As DHDK_UINT) As Boolean
        End Function

        Public Function getButtonName(ByVal iButton As UInteger, ByRef aName As String) As Boolean
            Dim sb As New StringBuilder(DHDK_CONST.StringBufferSize)
            If (Not DHDK_getButtonName(_hDevice, New UIntPtr(iButton), sb, New UIntPtr(Convert.ToUInt32(sb.Capacity)))) Then
                aName = ""
                Return False
            End If

            aName = sb.ToString
            Return True
        End Function

        'Return the DMX universe number supported by the device
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getDmxUniverseCount@4", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getDmxUniverseCount(ByVal hDevice As DHDK_DEVICE_HANDLE) As UIntPtr
        End Function

        Public Function getDmxUniverseCount() As UInteger
            Return DHDK_getDmxUniverseCount(_hDevice).ToUInt32
        End Function

        'Return maximum number of trigger on ports
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getMaxPortTriggerCount@4", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getMaxPortTriggerCount(ByVal hDevice As DHDK_DEVICE_HANDLE) As DHDK_UINT
        End Function

        Public Function getMaxPortTriggerCount() As DHDK_UINT
            Return DHDK_getMaxPortTriggerCount(_hDevice)
        End Function

        'Vérify if stand alone mode is supported on the device
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_isStandAloneSupported@4", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_isStandAloneSupported(ByVal hDevice As DHDK_DEVICE_HANDLE) As Boolean
        End Function

        Public Function isStandAloneSupported() As Boolean
            Return DHDK_isStandAloneSupported(_hDevice)
        End Function

        'Create a CSA show
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_createCsaShow@8", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_createCsaShow(ByVal nbChannels As DHDK_UINT, ByVal hDevice As DHDK_DEVICE_HANDLE) As DHDK_SHOW_HANDLE
        End Function

        Public Function createShow(ByVal _nbCanauxCreationShow As UIntPtr) As Show
            Return New Show(DHDK_createCsaShow(_nbCanauxCreationShow, _hDevice))
        End Function

        'Write the demo show
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_writeDemoShow@4", CharSet:=CharSet.Auto, CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_writeDemoShow(ByVal hDevice As DHDK_DEVICE_HANDLE) As Boolean
        End Function

        Public Function writeDemoShow() As Boolean
            Return DHDK_writeDemoShow(_hDevice)
        End Function

        'Write a show
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_writeShow@8", CharSet:=CharSet.Auto, CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_writeShow(ByVal hShow As DHDK_SHOW_HANDLE, ByVal hDevice As DHDK_DEVICE_HANDLE) As Boolean
        End Function

        Public Function writeShow(show As Show) As Boolean
            Dim hShow As DHDK_SHOW_HANDLE = show.getHandle()
            Return DHDK_writeShow(hShow, _hDevice)
        End Function

        'Retrieve an universe
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getDmxUniverse@8", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getDmxUniverse(ByVal hDevice As DHDK_DEVICE_HANDLE, ByVal universNumber As UIntPtr) As DHDK_DMX_UNIVERSE_HANDLE
        End Function

        'List of Universes
        Private _universeDic As Dictionary(Of DHDK_DMX_UNIVERSE_HANDLE, DmxUniverse) = New Dictionary(Of DHDK_DMX_UNIVERSE_HANDLE, DmxUniverse)()

        Public Function getDmxUnivers(ByVal universNumber As UInteger) As DmxUniverse
            Dim hUniverse As DHDK_DMX_UNIVERSE_HANDLE = DHDK_getDmxUniverse(_hDevice, New UIntPtr(universNumber))
            Dim result As DmxUniverse = Nothing

            If (hUniverse <> DHDK_INVALIDE_HANDLE) Then
                If (Not _universeDic.TryGetValue(hUniverse, result)) Then
                    result = New DmxUniverse(hUniverse)
                    _universeDic.Add(hUniverse, result)
                End If
            Else
                result = Nothing
            End If

            Return result
        End Function

        'Retrieve the max scene index
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getMaxSceneCount@4", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getMaxSceneCount(ByVal hDevice As DHDK_DEVICE_HANDLE) As DHDK_UINT
        End Function

        Public Function getMaxSceneCount() As DHDK_UINT
            Return DHDK_getMaxSceneCount(_hDevice)
        End Function

        'Retrieve the maximum number of channels
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getMaxChannels@4", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getMaxChannels(ByVal hDevice As DHDK_DEVICE_HANDLE) As DHDK_UINT
        End Function

        Public Function getMaxChannels() As DHDK_UINT
            Return DHDK_getMaxChannels(_hDevice)
        End Function

    End Class
End Namespace