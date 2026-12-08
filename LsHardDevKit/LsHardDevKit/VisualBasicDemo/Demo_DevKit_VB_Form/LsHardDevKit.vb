Imports System
Imports System.Runtime.InteropServices

Imports Demo_DevKit_VB_Form.LsHardDevKit.Device
Imports Demo_DevKit_VB_Form.LsHardDevKit.DmxUniverse

Imports DHDK_UINT = System.UIntPtr

Imports DHDK_DEVICE_HANDLE = System.UIntPtr
Imports DHDK_DMX_UNIVERSE_HANDLE = System.UIntPtr

Namespace LsHardDevKit

    Class DHDK_CONST
        Public Const StringBufferSize As Integer = 256
    End Class

    Public Class LsHardDevKit
        'First function to call
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_init@8", CharSet:=CharSet.Auto, CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Sub DHDK_init(ByVal protocols As UIntPtr, Optional ByRef softName As String = "Test")
        End Sub

        'Add & suffix
        '&HFFFFFFFF = -1 because it represent signed integer
        '&HFFFFFFFF& = 4294967295 because it represent unsigned integer
        Public Const UINT_ERROR As UInteger = &HFFFFFFFF&
        Public ReadOnly DHDK_UINT_ERROR As DHDK_UINT = UIntPtr.Subtract(UIntPtr.Zero, 1)
        Public ReadOnly DHDK_INVALIDE_HANDLE As DHDK_UINT = UIntPtr.Subtract(UIntPtr.Zero, 1)

        <Flags> Public Enum Protocols
            DASUSB = 1
            DASNET = 2
            ARTNET = 4
        End Enum

        Public Enum ErrorCode
            XHL_Error_NotSet = -1

            XHL_Error_NoError = 0
            XHL_Error_UnkownError   '< 1 for unkown

            XHL_Error_System_Network_LibraryNotInitilised  '< 2 For Windows only, probleme during WSA inisialisation
            XHL_Error_XHL_InternalNetworkError             '< 3 raised internally by XHL, when ethernet comunication is working whell, but unexpected result occured
            XHL_Error_XHL_InvalidSocket                    '< 4 
            XHL_Error_System_Network_ConnexionRefused      '< 5
            XHL_Error_System_Network_TimeOut               '< 6
            XHL_Error_System_BrokenPipe                    '< 7
            XHL_Error_System_InvalidSlot                   '< 8
            XHL_Error_System_BadFile                       '< 9
            XHL_Error_System_PermissionDenied              '< 10
            XHL_Error_System_OutOfMemory                   '< 11
            XHL_Error_XHL_DeviceNotOpen                    '< 12 try to perform action on a closed device
            XHL_Error_System_Network_ConnectionDisconnectByPeer '< 13
            XHL_Error_XHL_DeviceDisconnected               '< 14
            XHL_Error_XHL_InvalideUsbTransfert             '< 15
            XHL_Error_XHL_DeviceAlreadyUsed                '< 16 device is own by another application
            XHL_Error_XHL_TimeOut                          '< 17 time out 
            XHL_Error_XHL_InternalUsbError                 '< 18  raised internally to xhl, when USB resquest are properly performed, but unexpected result occured
            XHL_Error_XHL_FunctionalityNotSupportedByDevice '< 19
            XHL_Error_XHL_ShowSizeIsTooBig                 '< 20
            XHL_Error_XHL_ShowContainsTooMuchScene         '< 21
            XHL_Error_XHL_ShowContainsTooMuchTimeTrigger   '< 22
            XHL_Error_OutOfBounds                          '< 23
            XHL_Error_RTFM                                 '< 24 Read That funking Manual, generally all stupid error programmer can do without checking he can do it
            XHL_Error_XHL_DongleLimitation                 '< 25 try to perfome an operatioin not allowed due to dongle limitation
            XHL_Error_XHL_BadShowVersion                   '< 26 try to do operation on a version of show not suported
            XHL_Error_XHL_UnableToLoadShow                 '< 27 cannot load show, show may be cooupted
            XHL_Error_InvalidArgument                      '< 28 argument pased to XHL are not correct
            XHL_Error_TryAgain                             '< 29 user and or juste uper layer than XHL  should try again (or OS generated error not catch by XHL)
            XHL_Error_InterruptedSystemCall                '< 30
            XHL_Error_OperationNotPermitted                '< 31
            XHL_Error_System_Network_AddressAlreadyInUse   '< 32 Another program use already this network address (ip adress + port) Many XHL based program can be open together, socket will be shared, but XHL with some other program that don't share this socket can cause error.
            XHL_Error_FileNotFound                         '< 33
            XHL_Error_XHL_CommunicationError               '< 34 device don't reply as expected
            XHL_Error_XHL_DeviceAlreadyOpen                '< 35 the device is already open by curent XHL
            XHL_Error_XHL_FirmwareTooOld                   '< 36
            XHL_Error_XHL_FirmwareTooRecent                '< 37
            XHL_Error_System_Network_is_unreachable        '< 38 (system error) no network adapter avaible (Windows XP error)
            XHL_Error_System_Network_Insufficient_buffer_space '< 39
            XHL_Error_System_InvalidHandle                 '< 40 (system error) XHL try to use an invalid OS handle (genraly should be catch by XHL)
            XHL_Error_System_Network_No_route_to_host      '< 41
            XHL_Error_System_BadCommand                    '< 42
            XHL_Error_XHL_ShowCannotBeEmpty                '< 43
            XHL_Error_XHL_InternalUsbErrorPipe             '< 44 usb request ignored by device, malformed request, device cannot handle this request...
            XHL_Error_System_GenFailure                    '< 45 (system error) occure sometime on windows when unplug an USB device
            XHL_Error_System_IO                            '< 46 (system error) occure sometime on windows when unplug an USB device
            XHL_Error_System_InvalidAccessToMemoryLocation '< 47 (system error)
            XHL_Error_XHL_ShowFrequencyIsNotSupported      '< 48
            XHL_Error_XHL_ShowContaintsTwoMuchZone         '< 49
            XHL_Error_XHL_ShowContaintsTwoMuchPages        '< 50
            XHL_Error_XHL_CsaShowCannoContaintsEmptyScene  '< 51
            XHL_Error_System_Network_ConnectionAbordedLocaly '< 52
            XHL_Error_XHL_NapLimitation                    '< 53
            XHL_Error_XHL_InternalError                    '< 54 unexpedted stuf occure
            XHL_Error_System_Network_SocketAlreadyClosed   '< 55 (system errror) Sould be catch by XHL
            XHL_Error_XHL_MemoryIsEmpty                    '< 56 No SDcard
            XHL_Error_System_Operation_now_in_progress     '< 57 (system errror) Sould be catch by XHL
            XHL_Error_XHL_ShowTooMuchChannels              '< 58
            XHL_Error_System_Network_HostIsDown            '< 59
            XHL_Error_System_Class_Already_Exists          '< 60 (system errror) Sould be catch by XHL
            XHL_Error_XHL_UsbtransfertCanceled             '< 61 (system errror) Sould be catch by XHL
            XHL_Error_AlmostOneBusFailledToEnumerate       '< 62 genery error for multiple bus enumeration
            XHL_Error_XHL_OperationCannontBePerformedFromThisThread '< 63 Programe, (or XHL) try to perform request from invalid thread
            XHL_Error_XHL_TestFailled                      '< 64, generic error when a test during production failled
            XHL_Error_XHL_WrongSerialNumber                '< 65, device serial number is not in the expected range
            XHL_Error_XHL_TokenExpired                     '< 66, a production token is expired
            DHDK_Error_InvalidArguement                    '< 67 for DevKit layer: invalide argument
            DHDK_Error_InvalidHandle                       '< 68 for DevKit layer: invalide handle
            DHDK_Error_NotInitialized                      '< 69 for DevKit layer: try to use devkit withou initialize it
            DHDK_Error_HandleNoMoreValide                  '< 70 for DevKit layer: object associated to this handle has been destroyed
            XHL_Error_XHL_MissingFont                      '< 71 XHL cannot load font when wirting a show (generally font.ttc file in working directory)

            'sould be always the last
            XHL_Error_Count 'used for internal compilation
        End Enum

        Public Shared Sub init(ByVal protocols As Protocols)
            DHDK_init(New UIntPtr(Convert.ToUInt32(protocols)))
        End Sub

        'To call at the end of the program
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_deinit@0", CallingConvention:=CallingConvention.StdCall)> _
        Public Shared Sub deinit()
        End Sub

        'Enumerate available devices
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_enumerate@0", CallingConvention:=CallingConvention.StdCall)> _
        Public Shared Function enumerate() As Boolean
        End Function

        'Return the number of devices enumerated
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getDeviceCount@0", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getDeviceCount() As UIntPtr
        End Function

        Public Shared Function getDeviceCount() As UInteger
            Return DHDK_getDeviceCount().ToUInt32()
        End Function

        'Retrieve a device
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getDevice@4", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getDevice(ByVal iDevice As UIntPtr) As DHDK_DEVICE_HANDLE
        End Function

        'List of devices
        Private Shared _deviceDic As Dictionary(Of DHDK_DEVICE_HANDLE, Device) = New Dictionary(Of DHDK_DEVICE_HANDLE, Device)()

        Public Shared Function getDevice(ByVal iDevice As UInteger) As Device
            Dim hDevice As DHDK_DEVICE_HANDLE = DHDK_getDevice(New UIntPtr(iDevice))
            Dim device As Device = Nothing

            If (Not _deviceDic.TryGetValue(hDevice, device)) Then
                device = New Device(hDevice)
                _deviceDic.Add(hDevice, device)
            End If

            Return device
        End Function

        'Retrieve the last error
        <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_getLastError@0", CallingConvention:=CallingConvention.StdCall)> _
        Private Shared Function DHDK_getLastError() As UIntPtr
        End Function

        Public Shared Function getLastError() As ErrorCode
            Return DHDK_getLastError()
        End Function

    End Class
End Namespace