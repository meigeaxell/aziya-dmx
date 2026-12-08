Imports System.Windows.Forms
Imports System.Runtime.InteropServices

Imports DHDK_UINT = System.UIntPtr

Imports DHDK_TIME_TRIGGER_HANDLE = System.UIntPtr

Public Class TimeTrigger

    Public ReadOnly DHDK_INVALIDE_HANDLE As DHDK_UINT = UIntPtr.Subtract(UIntPtr.Zero, 1)

    Enum timeTriggerType
        BETWEEN_2DAYS_2HOURS_REPEAT
        EACH_DAYS_2HOURS_REPEAT
        SPECIFY_DAY_BETWEEN_2HOURS
        EACH_DAYS_SPECIFY_HOUR
        BETWEEN_2_DAYS_SPECIFY_HOUR
        SPECIFY_DAYS_SPECIFY_HOUR
    End Enum

    Private _timeTrigger As DHDK_TIME_TRIGGER_HANDLE

    Private _timeTriggerChoosen As timeTriggerType = timeTriggerType.BETWEEN_2DAYS_2HOURS_REPEAT

    Public Sub New()
        InitializeComponent()
    End Sub

    Public Function getHandle() As DHDK_TIME_TRIGGER_HANDLE
        Return _timeTrigger
    End Function

    Private Sub OK_Button_Click(ByVal sender As System.Object, ByVal e As System.EventArgs) Handles OK_Button.Click
        Me.DialogResult = System.Windows.Forms.DialogResult.OK

        Select Case _timeTriggerChoosen
            Case timeTriggerType.BETWEEN_2DAYS_2HOURS_REPEAT
                _timeTrigger = createTimeTriggerPeriodDayPeriodHour(
                                    fromDate.Value.Month,
                                    fromDate.Value.Day,
                                    fromHour.Value.Hour,
                                    fromHour.Value.Minute,
                                    toDate.Value.Month,
                                    toDate.Value.Day,
                                    toHour.Value.Hour,
                                    toHour.Value.Minute,
                                    eachTime.Value.Hour,
                                    eachTime.Value.Minute)

            Case timeTriggerType.EACH_DAYS_2HOURS_REPEAT
                _timeTrigger = createTimeTriggerEveryDayPeriodHour(
                                    fromHour.Value.Hour,
                                    fromHour.Value.Minute,
                                    toHour.Value.Hour,
                                    toHour.Value.Minute,
                                    eachTime.Value.Hour,
                                    eachTime.Value.Minute)

            Case timeTriggerType.SPECIFY_DAY_BETWEEN_2HOURS
                _timeTrigger = createTimeTriggerSpecificDayPeriodHour(
                                    aDay.Value.Month,
                                    aDay.Value.Day,
                                    fromHour.Value.Hour,
                                    fromHour.Value.Minute,
                                    toHour.Value.Hour,
                                    toHour.Value.Minute,
                                    eachTime.Value.Hour,
                                    eachTime.Value.Minute)

            Case timeTriggerType.EACH_DAYS_SPECIFY_HOUR
                _timeTrigger = createTimeTriggerEveryDayEveryHour(
                                    atTime.Value.Hour,
                                    atTime.Value.Minute)

            Case timeTriggerType.BETWEEN_2_DAYS_SPECIFY_HOUR
                _timeTrigger = createTimeTriggerPeriodDaySpecificHour(
                                    fromHour.Value.Hour,
                                    fromHour.Value.Minute,
                                    toHour.Value.Hour,
                                    toHour.Value.Minute,
                                    atTime.Value.Hour,
                                    atTime.Value.Minute)

            Case timeTriggerType.SPECIFY_DAYS_SPECIFY_HOUR
                _timeTrigger = createTimeTriggerSpecificDaySpecificHour(
                                    aDay.Value.Month,
                                    aDay.Value.Day,
                                    atTime.Value.Hour,
                                    atTime.Value.Minute)

            Case Else
                _timeTrigger = DHDK_INVALIDE_HANDLE

        End Select

        Me.Close()
    End Sub

    Private Sub Cancel_Button_Click(ByVal sender As System.Object, ByVal e As System.EventArgs) Handles Cancel_Button.Click
        Me.DialogResult = System.Windows.Forms.DialogResult.Cancel
        Me.Close()
    End Sub

    <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_createTimeTriggerPeriodDayPeriodHour@40", CallingConvention:=CallingConvention.StdCall)> _
    Private Shared Function DHDK_createTimeTriggerPeriodDayPeriodHour(ByVal fromMonth As DHDK_UINT, ByVal fromDay As DHDK_UINT, ByVal fromHour As DHDK_UINT, ByVal fromMinute As DHDK_UINT,
                                                                      ByVal toMonth As DHDK_UINT, ByVal toDay As DHDK_UINT, ByVal toHour As DHDK_UINT, ByVal toMinute As DHDK_UINT,
                                                                      ByVal repeatHour As DHDK_UINT, ByVal repeatMinute As DHDK_UINT) As DHDK_TIME_TRIGGER_HANDLE
    End Function

    Public Function createTimeTriggerPeriodDayPeriodHour(ByVal fromMonth As DHDK_UINT, ByVal fromDay As DHDK_UINT, ByVal fromHour As DHDK_UINT, ByVal fromMinute As DHDK_UINT,
                                                         ByVal toMonth As DHDK_UINT, ByVal toDay As DHDK_UINT, ByVal toHour As DHDK_UINT, ByVal toMinute As DHDK_UINT,
                                                         ByVal repeatHour As DHDK_UINT, ByVal repeatMinute As DHDK_UINT) As DHDK_TIME_TRIGGER_HANDLE
        Return DHDK_createTimeTriggerPeriodDayPeriodHour(fromMonth, fromDay, fromHour, fromMinute, toMonth, toDay, toHour, toMinute, repeatHour, repeatMinute)
    End Function

    <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_createTimeTriggerSpecificDayPeriodHour@32", CallingConvention:=CallingConvention.StdCall)> _
    Private Shared Function DHDK_createTimeTriggerSpecificDayPeriodHour(ByVal month As DHDK_UINT, ByVal day As DHDK_UINT, ByVal fromHour As DHDK_UINT, ByVal fromMinute As DHDK_UINT,
                                                                      ByVal toHour As DHDK_UINT, ByVal toMinute As DHDK_UINT,
                                                                      ByVal eachHour As DHDK_UINT, ByVal eachMinute As DHDK_UINT) As DHDK_TIME_TRIGGER_HANDLE
    End Function

    Public Function createTimeTriggerSpecificDayPeriodHour(ByVal month As DHDK_UINT, ByVal day As DHDK_UINT, ByVal fromHour As DHDK_UINT, ByVal fromMinute As DHDK_UINT,
                                                           ByVal toHour As DHDK_UINT, ByVal toMinute As DHDK_UINT,
                                                           ByVal eachHour As DHDK_UINT, ByVal eachMinute As DHDK_UINT) As DHDK_TIME_TRIGGER_HANDLE
        Return DHDK_createTimeTriggerSpecificDayPeriodHour(month, day, fromHour, fromMinute, toHour, toMinute, eachHour, eachMinute)
    End Function

    <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_createTimeTriggerPeriodDaySpecificHour@24", CallingConvention:=CallingConvention.StdCall)> _
    Private Shared Function DHDK_createTimeTriggerPeriodDaySpecificHour(ByVal fromMonth As DHDK_UINT, ByVal fromDay As DHDK_UINT,
                                                                      ByVal toMonth As DHDK_UINT, ByVal toDay As DHDK_UINT,
                                                                      ByVal hour As DHDK_UINT, ByVal minute As DHDK_UINT) As DHDK_TIME_TRIGGER_HANDLE
    End Function

    Public Function createTimeTriggerPeriodDaySpecificHour(ByVal fromMonth As DHDK_UINT, ByVal fromDay As DHDK_UINT,
                                                           ByVal toMonth As DHDK_UINT, ByVal toDay As DHDK_UINT,
                                                           ByVal hour As DHDK_UINT, ByVal minute As DHDK_UINT) As DHDK_TIME_TRIGGER_HANDLE
        Return DHDK_createTimeTriggerPeriodDaySpecificHour(fromMonth, fromDay, toMonth, toDay, hour, minute)
    End Function

    <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_createTimeTriggerSpecificDaySpecificHour@16", CallingConvention:=CallingConvention.StdCall)> _
    Private Shared Function DHDK_createTimeTriggerSpecificDaySpecificHour(ByVal month As DHDK_UINT, ByVal day As DHDK_UINT,
                                                                      ByVal hour As DHDK_UINT, ByVal minute As DHDK_UINT) As DHDK_TIME_TRIGGER_HANDLE
    End Function

    Public Function createTimeTriggerSpecificDaySpecificHour(ByVal month As DHDK_UINT, ByVal day As DHDK_UINT,
                                                             ByVal hour As DHDK_UINT, ByVal minute As DHDK_UINT) As DHDK_TIME_TRIGGER_HANDLE
        Return DHDK_createTimeTriggerSpecificDaySpecificHour(month, day, hour, minute)
    End Function

    <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_createTimeTriggerEveryDayPeriodHour@24", CallingConvention:=CallingConvention.StdCall)> _
    Private Shared Function DHDK_createTimeTriggerEveryDayPeriodHour(ByVal fromHour As DHDK_UINT, ByVal fromMinute As DHDK_UINT,
                                                                     ByVal toHour As DHDK_UINT, ByVal toMinute As DHDK_UINT,
                                                                     ByVal eachHour As DHDK_UINT, ByVal eachMinute As DHDK_UINT) As DHDK_TIME_TRIGGER_HANDLE
    End Function

    Public Function createTimeTriggerEveryDayPeriodHour(ByVal fromHour As DHDK_UINT, ByVal fromMinute As DHDK_UINT,
                                                        ByVal toHour As DHDK_UINT, ByVal toMinute As DHDK_UINT,
                                                        ByVal eachHour As DHDK_UINT, ByVal eachMinute As DHDK_UINT) As DHDK_TIME_TRIGGER_HANDLE
        Return DHDK_createTimeTriggerEveryDayPeriodHour(fromHour, fromMinute, toHour, toMinute, eachHour, eachMinute)
    End Function

    <DllImport("LsHardDevKit.dll", EntryPoint:="_DHDK_createTimeTriggerEveryDayEveryHour@8", CallingConvention:=CallingConvention.StdCall)> _
    Private Shared Function DHDK_createTimeTriggerEveryDayEveryHour(ByVal hour As DHDK_UINT, ByVal minute As DHDK_UINT) As DHDK_TIME_TRIGGER_HANDLE
    End Function

    Public Function createTimeTriggerEveryDayEveryHour(ByVal hour As DHDK_UINT, ByVal minute As DHDK_UINT) As DHDK_TIME_TRIGGER_HANDLE
        Return DHDK_createTimeTriggerEveryDayEveryHour(hour, minute)
    End Function

    Private Sub RadioButton_between2Days2HoursRepeat_Click(sender As Object, e As EventArgs) Handles RadioButton_between2Days2HoursRepeat.Click
        aDay.Enabled = False
        fromDate.Enabled = True
        toDate.Enabled = True
        fromHour.Enabled = True
        toHour.Enabled = True
        eachTime.Enabled = True
        atTime.Enabled = False

        _timeTriggerChoosen = timeTriggerType.BETWEEN_2DAYS_2HOURS_REPEAT
    End Sub

    Private Sub RadioButton_between2DaysSpecificHour_Click(sender As Object, e As EventArgs) Handles RadioButton_between2DaysSpecificHour.Click
        aDay.Enabled = False
        fromDate.Enabled = True
        toDate.Enabled = True
        fromHour.Enabled = False
        toHour.Enabled = False
        eachTime.Enabled = False
        atTime.Enabled = True

        _timeTriggerChoosen = timeTriggerType.BETWEEN_2_DAYS_SPECIFY_HOUR
    End Sub

    Private Sub RadioButton_eachDaysSpecificHour_Click(sender As Object, e As EventArgs) Handles RadioButton_eachDaysSpecificHour.Click
        aDay.Enabled = False
        fromDate.Enabled = False
        toDate.Enabled = False
        fromHour.Enabled = False
        toHour.Enabled = False
        eachTime.Enabled = False
        atTime.Enabled = True

        _timeTriggerChoosen = timeTriggerType.EACH_DAYS_SPECIFY_HOUR
    End Sub

    Private Sub RadioButton_SpecificDayBetween2HoursRepeat_Click(sender As Object, e As EventArgs) Handles RadioButton_SpecificDayBetween2HoursRepeat.Click
        aDay.Enabled = True
        fromDate.Enabled = False
        toDate.Enabled = False
        fromHour.Enabled = True
        toHour.Enabled = True
        eachTime.Enabled = True
        atTime.Enabled = False

        _timeTriggerChoosen = timeTriggerType.SPECIFY_DAY_BETWEEN_2HOURS
    End Sub

    Private Sub RadioButton_eachDays2HoursRepeat_Click(sender As Object, e As EventArgs) Handles RadioButton_eachDays2HoursRepeat.Click
        aDay.Enabled = False
        fromDate.Enabled = False
        toDate.Enabled = False
        fromHour.Enabled = True
        toHour.Enabled = True
        eachTime.Enabled = True
        atTime.Enabled = False

        _timeTriggerChoosen = timeTriggerType.EACH_DAYS_2HOURS_REPEAT
    End Sub

    Private Sub RadioButton_specificDaySpecificHour_Click(sender As Object, e As EventArgs) Handles RadioButton_specificDaySpecificHour.Click
        aDay.Enabled = True
        fromDate.Enabled = False
        toDate.Enabled = False
        fromHour.Enabled = False
        toHour.Enabled = False
        eachTime.Enabled = False
        atTime.Enabled = True

        _timeTriggerChoosen = timeTriggerType.SPECIFY_DAYS_SPECIFY_HOUR
    End Sub

    Private Sub TimeTrigger_Paint(sender As Object, e As PaintEventArgs) Handles MyBase.Paint
        e.Graphics.DrawLine(Pens.Black, 279, 15, 279, 242)
    End Sub
End Class
