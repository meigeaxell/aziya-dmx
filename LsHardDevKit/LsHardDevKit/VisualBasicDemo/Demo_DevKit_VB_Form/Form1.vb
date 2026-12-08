Imports System
Imports System.Linq
Imports System.Data
Imports System.Text
Imports System.Timers
Imports System.Drawing
Imports System.Diagnostics
Imports System.Windows.Forms
Imports System.ComponentModel

Imports Demo_DevKit_VB_Form.LsHardDevKit

Imports DHDK_UINT = System.UIntPtr

Public Class Form1

    Public ReadOnly DHDK_INVALIDE_HANDLE As DHDK_UINT = UIntPtr.Subtract(UIntPtr.Zero, 1)

    Private _show As LsHardDevKit.Show
    Private _nbCreatingChannelsShow As DHDK_UINT
    Private _device As LsHardDevKit.Device
    Private _dmxUniverse As LsHardDevKit.DmxUniverse
    Private _timer As System.Timers.Timer
    Private _trackBarList As List(Of TrackBar) = New List(Of TrackBar)
    Private _checkBoxList As List(Of CheckBox) = New List(Of CheckBox)
    Private _dmxBuffer(512) As Byte
    Dim CheckBoxesGroup() As CheckBox
    Dim dic As Dictionary(Of Device, String) = New Dictionary(Of Device, String)()

    Public ReadOnly DHDK_DMXOUT As DHDK_UINT = UIntPtr.Subtract(UIntPtr.Zero, 1)
    Public ReadOnly DHDK_DMXIN As DHDK_UINT = UIntPtr.Subtract(UIntPtr.Zero, 2)

    <Flags> Public Enum Display
        NONE = 0
        ALL = 1
        SHOW_CREATION = 2
        ALL_EXCEPT_WRITE_AND_REMOVE_BUTTONS = 3
        ALL_EXCEPT_REMOVE_SCENE = 5
        ALL_EXCEPT_ADD_SCENE = 7
        ALL_EXCEPT_REMOVE_STEP = 9
        ALL_EXCEPT_ADD_STEP = 11
    End Enum

    Public Sub New()
        InitializeComponent()
        _timer = New System.Timers.Timer(40) 'Each 40ms, 25Hz
        AddHandler _timer.Elapsed, AddressOf OnTimedEvent

        _dmxBuffer(512) = New Byte
        _device = Nothing

        '   Tab Initialization
        ButtonEnumerate.Enabled = False
        combobox_Devices.Enabled = False

        ButtonOpen.Enabled = False

        '   Tab Live
        CheckBoxesGroup = New CheckBox() {Me.CheckBox1, Me.CheckBox2, Me.CheckBox3, Me.CheckBox4, Me.CheckBox5, Me.CheckBox6, Me.CheckBox7, Me.CheckBox8}
        numericUpDownDmxChannel.Maximum = 512
        trackBarDmxValue.Maximum = 255
        LabelStatusButtons.Text = ""

        ShowLive(False)

        '   Tab Stand Alone
        NumericUpDownNbChannels.Maximum = 512

        NumericUpDownFadeTime.Maximum = 60
        NumericUpDownFadeTime.Increment = 0.04
        NumericUpDownHoldTime.Maximum = 60
        NumericUpDownHoldTime.Increment = 0.04

        ShowAutonome(Display.NONE)

        '   Tab Finalization
        ButtonClose.Enabled = False

        ButtonUnload.Enabled = False
    End Sub

    Private Sub OnTimedEvent(source As Object, ByVal e As ElapsedEventArgs)
        If (_device IsNot Nothing) Then
            If (_dmxUniverse IsNot Nothing) Then
                If (radioButtonDmxOut.Checked) Then
                    'Send
                    If (Not _dmxUniverse.sendDmx(_dmxBuffer)) Then
                        'Errors management
                        MessageBox.Show("An error occured when sending DMX" + vbNewLine + "XHL Error: " + LsHardDevKit.LsHardDevKit.getLastError().ToString())
                    End If
                End If

                If (radioButtonDmxIn.Checked) Then
                    'Receive
                    If (_dmxUniverse.receiveDmx(_dmxBuffer)) Then
                        'GUI Update with the DMX buffer
                        Invoke(New MethodInvoker(
                            Sub()
                                Dim iChanel As Integer = numericUpDownDmxChannel.Value
                                If ((iChanel >= 0) And (iChanel <= _dmxBuffer.Length)) Then
                                    trackBarDmxValue.Value = _dmxBuffer.GetValue(iChanel)
                                End If
                            End Sub))
                    Else
                        Invoke(New MethodInvoker(
                               Sub()
                                   'Errors management
                                   Console.WriteLine("An error occured when receiving DMX\n" + LsHardDevKit.LsHardDevKit.getLastError().ToString())
                               End Sub))
                    End If
                End If
            End If

            'Step 7: Play with IO Ports
            Dim port As UInteger = _device.getPort()
            If (port <> LsHardDevKit.LsHardDevKit.UINT_ERROR) Then
                'GUI Update

                Invoke(New MethodInvoker(
                Sub()
                    For cpt = 0 To 7 Step 1
                        CheckBoxesGroup(cpt).Enabled = (port And (1 << cpt)) > 0
                        CheckBoxesGroup(cpt).Checked = (port And (1 << cpt)) > 0
                    Next
                End Sub))
            End If

            'Step 8: Play with Buttons
            Invoke(New MethodInvoker(
            Sub()
                Dim i As Integer = comboBoxButton.SelectedIndex

                If (i <> -1) Then
                    Dim btState As UInteger = _device.getButtonState(i)

                    Select Case btState
                        Case LsHardDevKit.LsHardDevKit.UINT_ERROR
                            LabelStatusButtons.Text = "XHL Error: " + LsHardDevKit.LsHardDevKit.getLastError().ToString()
                        Case 0
                            LabelStatusButtons.Text = "Released"
                        Case 1
                            LabelStatusButtons.Text = "Pressed"
                        Case Else
                            'Unmanaged state
                            Debug.Assert(False)
                    End Select
                End If
            End Sub))
        End If
    End Sub

    Private Sub Button_ChargerDHDK_Click(sender As Object, e As EventArgs) Handles Load.Click
        'Loading of the DHDK
        Dim protocol As LsHardDevKit.LsHardDevKit.Protocols = 0

        If (checkBoxDasUsb.Checked) Then
            protocol = protocol Or LsHardDevKit.LsHardDevKit.Protocols.DASUSB
        End If
        If (checkBoxDasNet.Checked) Then
            protocol = protocol Or LsHardDevKit.LsHardDevKit.Protocols.DASNET
        End If
        If (checkBoxArtNet.Checked) Then
            protocol = protocol Or LsHardDevKit.LsHardDevKit.Protocols.ARTNET
        End If

        ButtonEnumerate.Enabled = True
        combobox_Devices.Enabled = True

        ButtonUnload.Enabled = True

        LsHardDevKit.LsHardDevKit.init(protocol)
    End Sub

    Private Sub Button_Enumerer_Click(sender As Object, e As EventArgs) Handles ButtonEnumerate.Click
        dic.Clear()
        combobox_Devices.SelectedIndex = -1
        combobox_Devices.DataSource = Nothing
        _device = Nothing 'The new enumeration invalidate all the previous devices

        'Enumeration
        If (Not LsHardDevKit.LsHardDevKit.enumerate()) Then
            MessageBox.Show("Enumeration Error: " + LsHardDevKit.LsHardDevKit.getLastError().ToString())
            Return
        End If

        'Build the devices list
        If (LsHardDevKit.LsHardDevKit.getDeviceCount <> 0) Then
            For cpt As UInteger = 0 To (LsHardDevKit.LsHardDevKit.getDeviceCount - 1) Step 1
                Dim itemStr As String = String.Empty
                Dim device As Device = LsHardDevKit.LsHardDevKit.getDevice(cpt)

                Dim protocol As LsHardDevKit.LsHardDevKit.Protocols = device.getProtocol()
                Select Case protocol
                    Case LsHardDevKit.LsHardDevKit.Protocols.DASUSB
                        itemStr += "[DASUSB] "
                    Case LsHardDevKit.LsHardDevKit.Protocols.DASNET
                        itemStr += "[DASNET] "
                    Case LsHardDevKit.LsHardDevKit.Protocols.ARTNET
                        itemStr += "[ARTNET] "
                    Case Else
                        itemStr += "[UNKNOW] "
                End Select

                Dim deviceTypeName As String = String.Empty
                If (device.getTypeName(deviceTypeName)) Then
                    itemStr += deviceTypeName
                End If

                Dim deviceName As String = String.Empty
                If (device.getName(deviceName)) Then
                    itemStr += " - "
                    itemStr += deviceName
                End If

                Dim serialNumber As UInteger = device.getSerial()
                If (serialNumber <> LsHardDevKit.LsHardDevKit.UINT_ERROR) Then
                    itemStr += " [" + serialNumber.ToString() + "]"
                End If

                If (Not dic.ContainsValue(itemStr)) Then
                    dic.Add(device, itemStr)
                End If
            Next
        End If

        If (dic.Count > 0) Then
            combobox_Devices.DataSource = New BindingSource(dic, Nothing)
            combobox_Devices.DisplayMember = "Value"
            combobox_Devices.ValueMember = "Key"

            ButtonOpen.Enabled = True
        End If
    End Sub

    Private Sub combobox_SelectedIndexChanged_Devices(sender As Object, e As EventArgs) Handles combobox_Devices.SelectedIndexChanged
        If (combobox_Devices.SelectedItem IsNot Nothing) Then
            Dim SelectedObject As KeyValuePair(Of Device, String) = combobox_Devices.SelectedItem
            _device = SelectedObject.Key
        Else
            _device = Nothing
        End If
    End Sub

    'Open the device
    Private Sub Button_Ouvrir_Click(sender As Object, e As EventArgs) Handles ButtonOpen.Click
        numericUpDownUniverse.Enabled = True
        ButtonClose.Enabled = True
        ButtonOpen.Enabled = False

        If (Not _device.openDevice()) Then
            MessageBox.Show("Error while oppening the device: " + LsHardDevKit.LsHardDevKit.getLastError().ToString())
        Else
            Dim universeCount As UInteger = _device.getDmxUniverseCount()

            If (universeCount = LsHardDevKit.LsHardDevKit.UINT_ERROR) Then
                MessageBox.Show("An error occured while retrieving universe(s) number" + vbNewLine + "XHL Error: " + LsHardDevKit.LsHardDevKit.getLastError().ToString())
            ElseIf (universeCount = 0) Then
                radioButtonDmxOut.Enabled = False
                radioButtonDmxIn.Enabled = False
                numericUpDownDmxChannel.Enabled = False
                trackBarDmxValue.Enabled = False
                numericUpDownUniverse.Maximum = 0

                '   Tab Stand Alone
                ShowAutonome(Display.NONE)

            Else
                radioButtonDmxOut.Enabled = True    '(_dmxUniverse.getSupportedFeatures() And DmxUniverse.WorkingMode.DmxOut)
                radioButtonDmxIn.Enabled = True     '(_dmxUniverse.getSupportedFeatures() And DmxUniverse.WorkingMode.DmxIn)
                numericUpDownDmxChannel.Enabled = True
                trackBarDmxValue.Enabled = True
                numericUpDownUniverse.Maximum = universeCount - 1

                Dim channelsMax As UInteger = _device.getMaxChannels()
                If (channelsMax <> 0) Then
                    numericUpDownDmxChannel.Maximum = channelsMax
                    NumericUpDownNbChannels.Maximum = channelsMax
                End If
                '   Tab Stand Alone
                If _device.isStandAloneSupported() Then
                    ShowAutonome(Display.SHOW_CREATION)
                End If

            End If

            'Preparation of the Step 8
            Dim btCount As UInteger = _device.getButtonCount()

            If (btCount = LsHardDevKit.LsHardDevKit.UINT_ERROR) Then
                If (LsHardDevKit.LsHardDevKit.getLastError() <> LsHardDevKit.LsHardDevKit.ErrorCode.XHL_Error_XHL_FunctionalityNotSupportedByDevice) Then
                    MessageBox.Show("An error occured while retrieving button(s) number" + vbNewLine + "XHL Error: " + LsHardDevKit.LsHardDevKit.getLastError().ToString())
                Else
                    Invoke(New MethodInvoker(
                    Sub()
                        For cpt = 0 To 7 Step 1
                            CheckBoxesGroup(cpt).Enabled = False
                        Next
                    End Sub))

                    LabelStatusButtons.Text = "Not Supported"
                End If
                comboBoxButton.Enabled = False
            ElseIf (btCount = 0) Then
                comboBoxButton.Enabled = False
            Else
                comboBoxButton.Enabled = True
                comboBoxButton.Items.Clear()

                For cpt As UInteger = 0 To (btCount - 1) Step 1
                    Dim itemStr As String = String.Empty

                    If (_device.getButtonName(cpt, itemStr)) Then
                        comboBoxButton.Items.Add(itemStr)
                    Else
                        comboBoxButton.Items.Add("Button " + cpt)
                    End If
                Next
            End If

            'Preparation of the timer for Steps 6, 7 and 8
            If (Not _timer.Enabled) Then
                _timer.Start()
            End If
            numericUpDownUniverse.Value = 0
            numericUpDownUniverse_ValueChanged(sender, e)

            TabList.SelectedTab = TabPage2
        End If

    End Sub

    'Step 5: universe choice
    Private Sub numericUpDownUniverse_ValueChanged(sender As Object, e As EventArgs) Handles numericUpDownUniverse.ValueChanged
        radioButtonDmxOut.Checked = False
        radioButtonDmxIn.Checked = False

        _dmxUniverse = _device.getDmxUnivers(numericUpDownUniverse.Value)
        If (IsNothing(_dmxUniverse)) Then
            MessageBox.Show("An error occured while choosing the universe" + vbNewLine + "XHL Error: " + LsHardDevKit.LsHardDevKit.getLastError().ToString())
        Else
            Dim univFeature As DmxUniverse.WorkingMode = _dmxUniverse.getSupportedFeatures()

            radioButtonDmxIn.Enabled = univFeature.HasFlag(DmxUniverse.WorkingMode.DmxIn)
            radioButtonDmxOut.Enabled = univFeature.HasFlag(DmxUniverse.WorkingMode.DmxOut)

            radioButtonDmxOut.Checked = radioButtonDmxOut.Enabled
            If (Not radioButtonDmxOut.Checked) Then
                radioButtonDmxIn.Checked = radioButtonDmxIn.Enabled
            End If
        End If
    End Sub

    'Spécify what we want when the Elapsed event is raised

    'Step 6:
    Private Sub radioButtonDmxOut_CheckedChanged(sender As Object, e As EventArgs) Handles radioButtonDmxOut.CheckedChanged
        If (radioButtonDmxOut.Checked) Then
            trackBarDmxValue.Enabled = True
            If (_dmxUniverse IsNot Nothing) Then
                _dmxUniverse.configureAs(DmxUniverse.WorkingMode.DmxOut)
            End If
        End If
    End Sub

    Private Sub radioButtonDmxIn_CheckedChanged(sender As Object, e As EventArgs) Handles radioButtonDmxIn.CheckedChanged
        If (radioButtonDmxIn.Checked) Then
            trackBarDmxValue.Enabled = False
            If (_dmxUniverse IsNot Nothing) Then
                _dmxUniverse.configureAs(DmxUniverse.WorkingMode.DmxIn)
            End If
        End If
    End Sub

    'Step 7: Play with the DMX

    Private Sub numericUpDownChannel_ValueChanged(sender As Object, e As EventArgs) Handles numericUpDownDmxChannel.ValueChanged
        trackBarDmxValue.Value = _dmxBuffer(numericUpDownDmxChannel.Value)
    End Sub

    Private Sub trackBarDmxValue_Scroll(sender As Object, e As EventArgs) Handles trackBarDmxValue.Scroll
        If (radioButtonDmxOut.Checked) Then
            'We're in sending mode: DmxBuffer update on GUI
            Dim iChanel As Integer = numericUpDownDmxChannel.Value
            If ((iChanel >= 0) And (iChanel <= _dmxBuffer.Length)) Then
                _dmxBuffer(iChanel) = trackBarDmxValue.Value
            End If
        End If
    End Sub

    'Tab Stand Alone
    Private Sub ButtonWriteDemoShow_Click(sender As Object, e As EventArgs) Handles ButtonWriteDemoShow.Click
        If (_timer.Enabled) Then
            _timer.Stop()
        End If
        If (_device.writeDemoShow()) Then
            MessageBox.Show(Me, "Demo show was written successfully!", "Succes")
        Else
            MessageBox.Show(Me, "Demo show was not properly written!" + vbNewLine + "XHL Error: " + LsHardDevKit.LsHardDevKit.getLastError().ToString(), "Fail")
        End If
    End Sub

    Private Sub ButtonCreateNewShow_Click(sender As Object, e As EventArgs) Handles ButtonCreateNewShow.Click
        If (_timer.Enabled) Then
            _timer.Stop()
        End If
        If (_show IsNot Nothing) Then
            'Remove existing show
            _show.deleteShow()
            _show = Nothing

            'Clean the GUI
            _trackBarList.Clear()
            _checkBoxList.Clear()
            TableLayoutPanel1.Controls.Clear()

            ListBoxScene.Items.Clear()
            ListBoxStep.Items.Clear()
        End If

        _nbCreatingChannelsShow = NumericUpDownNbChannels.Value

        If (_nbCreatingChannelsShow = 0) Then
            MessageBox.Show(Me, "Impossible to create a show with 0 channels!", "Error")
        Else
            _show = _device.createShow(_nbCreatingChannelsShow)
        End If

        If (_show IsNot Nothing) Then

            For cnt As Integer = 0 To _nbCreatingChannelsShow - 1 Step 1
                Dim currentTrackBar As TrackBar = New TrackBar()
                Dim currentCheckBox As CheckBox = New CheckBox()

                currentTrackBar.Maximum = 255
                currentTrackBar.Minimum = 0
                currentTrackBar.Orientation = Orientation.Vertical
                currentTrackBar.TickStyle = TickStyle.Both
                currentTrackBar.Dock = DockStyle.Bottom Or DockStyle.Top
                currentTrackBar.AutoSize = True

                AddHandler currentTrackBar.Scroll, AddressOf trackBarsStandAloneValue_Scroll  'Allow to call the same function "trackBarsAutonomeValue_Scroll" for each track bars when "Scroll" event is raised

                currentCheckBox.Checked = _show.hasFadeTransitionChannel(cnt)
                currentCheckBox.Text = ""
                currentCheckBox.Margin = New Padding(17.5, 0, 0, 0)
                currentCheckBox.AutoSize = True

                AddHandler currentCheckBox.CheckedChanged, AddressOf checkBoxesStandAloneChecked_Changed  'Allow to call the same function "checkBoxesAutonomeChecked_Changed" for each check boxes when "CheckedChanged" event is raised

                _trackBarList.Add(currentTrackBar)
                _checkBoxList.Add(currentCheckBox)

                TableLayoutPanel1.Controls.Add(currentTrackBar, cnt, 0)
                TableLayoutPanel1.Controls.Add(currentCheckBox, cnt, 1)

            Next

            ShowAutonome(Display.ALL_EXCEPT_WRITE_AND_REMOVE_BUTTONS)
        End If
    End Sub

    Private Sub checkBoxesStandAloneChecked_Changed()
        For cnt As Integer = 0 To _nbCreatingChannelsShow - 1 Step 1
            Dim currentCheckBox As CheckBox = _checkBoxList.ElementAt(cnt)
            _show.setFadeTransitionChannel(cnt, currentCheckBox.Checked)
        Next
    End Sub

    Private Sub trackBarsStandAloneValue_Scroll()
        Dim currentStep As Steps = _show.getSceneFromCounter(ListBoxScene.SelectedIndex, True).getStep(ListBoxStep.SelectedIndex)

        For cnt As Integer = 0 To _nbCreatingChannelsShow - 1 Step 1
            Dim currentTrackBar As TrackBar = _trackBarList.ElementAt(cnt)
            currentStep.setValue(cnt, currentTrackBar.Value)
        Next
    End Sub

    Private Sub ButtonAddScene_Click(sender As Object, e As EventArgs) Handles ButtonAddScene.Click
        If (_show IsNot Nothing) Then
            If (ListBoxScene.Items.Count <= _device.getMaxSceneCount().ToUInt32) Then
                Dim name As String = _show.addScene()
                ListBoxScene.Items.Insert(ListBoxScene.Items.Count, name)
                ListBoxScene.SelectedIndex = ListBoxScene.Items.Count - 1

                If (ListBoxScene.Items.Count <> 0) Then
                    ShowAutonome(Display.ALL)
                End If

                If (ListBoxScene.Items.Count = _device.getMaxSceneCount()) Then
                    ShowAutonome(Display.ALL_EXCEPT_ADD_SCENE)
                End If
            End If
        End If
    End Sub

    Private Sub ButtonRemoveScene_Click(sender As Object, e As EventArgs) Handles ButtonRemoveScene.Click
        If (_show IsNot Nothing) Then
            If (ListBoxScene.SelectedItems.Count <> 0) Then
                If (_show.deleteScene(ListBoxScene.SelectedIndex)) Then
                    updateListScene()
                End If
            End If
        End If

        If (ListBoxScene.Items.Count = 0) Then
            ShowAutonome(Display.ALL_EXCEPT_WRITE_AND_REMOVE_BUTTONS)
        End If

        If (ListBoxScene.Items.Count = 1) Then
            ShowAutonome(Display.ALL_EXCEPT_REMOVE_SCENE)
        End If
    End Sub

    Private Sub ButtonAddPortTrigger_Click(sender As Object, e As EventArgs) Handles ButtonAddPortTrigger.Click
        If (_show IsNot Nothing) Then
            If (ListBoxScene.SelectedItems.Count <> 0) Then
                Dim items As List(Of String) = New List(Of String)
                Dim numberPort As Integer = _device.getMaxPortTriggerCount()

                items.Add("None")
                For cntPort As Integer = 1 To numberPort Step 1
                    items.Add("Port " + cntPort.ToString())
                Next

                For cntAddress As Integer = 1 To 255 Step 1
                    items.Add("Address " + cntAddress.ToString())
                Next

                'User select an item of the "items" in the generated InputDialog
                Dim result As Integer = -1
                Dim ok As Windows.Forms.DialogResult = InputDialog.ShowDialog("Port/Address trigerring", "Select the port/address trigger :", items, result)

                If (ok = Windows.Forms.DialogResult.OK And result <> -1) Then
                    Dim currentScene As Scenes = _show.getSceneFromCounter(ListBoxScene.SelectedIndex, True)
                    If (result > numberPort) Then
                        currentScene.setTriggerAddress(result - 8)
                    ElseIf (result > 0) Then
                        currentScene.addTriggerPort(result)
                    End If
                End If
            Else
                MessageBox.Show(Me, "You must select a Scene!", "Error")
            End If
        End If

        updateListScene()
    End Sub

    Private Sub ButtonAddTimeTrigger_Click(sender As Object, e As EventArgs) Handles ButtonAddTimeTrigger.Click
        If (_show IsNot Nothing) Then
            If (ListBoxScene.SelectedItems.Count <> 0) Then
                Dim timeTrigger As TimeTrigger = New TimeTrigger()
                timeTrigger.ShowDialog()

                If (timeTrigger.getHandle() <> DHDK_INVALIDE_HANDLE) Then
                    _show.getSceneFromCounter(ListBoxScene.SelectedIndex, True).addTimeTrigger(_show.getHandle(), timeTrigger.getHandle())
                    updateListScene()
                Else
                    MessageBox.Show(Me, "Wrong parameters !!", "Error")
                End If
            Else
                MessageBox.Show(Me, "You must select a Scene!", "Error")
            End If
        End If
    End Sub

    Private Sub ButtonAddStep_Click(sender As Object, e As EventArgs) Handles ButtonAddStep.Click
        If (_show IsNot Nothing) Then
            If (_show.sceneCount <> 0) Then
                _show.addStep(ListBoxScene.SelectedIndex, True)
                updateListStep()
                ListBoxStep.SelectedIndex = ListBoxStep.Items.Count - 1

                If (ListBoxStep.Items.Count <> 0) Then
                    ShowAutonome(Display.ALL)
                End If
            End If
        End If
    End Sub

    Private Sub ButtonRemoveStep_Click(sender As Object, e As EventArgs) Handles ButtonRemoveStep.Click
        If (_show IsNot Nothing) Then
            If (_show.sceneCount <> 0) Then
                _show.deleteStep(ListBoxScene.SelectedIndex, ListBoxStep.SelectedIndex)
                updateListStep()

                If (ListBoxStep.Items.Count = 0) Then
                    ShowAutonome(Display.ALL_EXCEPT_WRITE_AND_REMOVE_BUTTONS)
                End If

                If (ListBoxStep.Items.Count = 1) Then
                    ShowAutonome(Display.ALL_EXCEPT_REMOVE_STEP)
                End If
            End If
        End If
    End Sub

    Private Sub ListBoxScene_SelectedIndexChanged(sender As Object, e As EventArgs) Handles ListBoxScene.SelectedIndexChanged
        If (_show IsNot Nothing) Then
            If (ListBoxScene.SelectedItems.Count <> 0) Then
                updateListStep()
            End If
        End If
    End Sub

    Public Sub updateListScene()
        If (_show IsNot Nothing) Then
            If (ListBoxScene.SelectedItems.Count <> 0) Then
                ListBoxScene.Items.Clear()

                'Add each scene in 'ListBoxScene'
                For cnt As Integer = 0 To _show.sceneCount() - 1 Step 1
                    Dim currentScene As Scenes = _show.getSceneFromCounter(cnt, True)

                    Dim sceneName As String = _show.getEnglishNameForSceneCounter(cnt)

                    'Port Trigger
                    If (currentScene.getAddressTrigger() <> 0) Then
                        sceneName += " | Address " + currentScene.getAddressTrigger().ToString()
                    End If

                    'Time Trigger
                    If (currentScene.getCountTimeTrigger() > 0) Then
                        Dim sbNameTimeTrigger As New StringBuilder(128)
                        For incTimer As Integer = 0 To currentScene.getCountTimeTrigger() - 1 Step 1
                            If (currentScene.getTimeTriggerDescription(currentScene.getTimeTrigger(incTimer), sbNameTimeTrigger)) Then
                                sceneName += " | TimeTrigger " + sbNameTimeTrigger.ToString()
                            End If
                        Next
                    End If

                    'Add the scene in the scene list
                    ListBoxScene.Items.Insert(cnt, sceneName)
                Next
                'Then call 'ListBoxScene_SelectedIndexChanged' by selecting the first step
                ListBoxScene.SelectedIndex = ListBoxScene.Items.Count - 1
            End If
        End If
    End Sub

    Public Sub updateListStep()
        If (_show IsNot Nothing) Then
            If (ListBoxScene.SelectedItems.Count <> 0) Then
                ListBoxStep.Items.Clear()
                Dim currentScene As Scenes = _show.getSceneFromCounter(ListBoxScene.SelectedIndex, True)
                'Add each steps of the scene in 'ListBoxStep'
                For cnt As Integer = 0 To currentScene.getCountSteps() - 1 Step 1
                    Dim currentStep As Steps = currentScene.getStep(cnt)
                    Dim stepName As String = "Step " + Convert.ToString(cnt + 1) +
                        ", fade: " + Convert.ToString(currentStep.getFadeTime() / 1000) +
                        ", hold: " + Convert.ToString(currentStep.getHoldTime() / 1000) 'To convert from milliseconds to seconds
                    ListBoxStep.Items.Insert(cnt, stepName)
                Next
                'Then call 'ListBoxStep_SelectedIndexChanged' by selecting the first step
                ListBoxStep.SelectedIndex = ListBoxStep.Items.Count - 1
            End If
        End If
    End Sub

    Private Sub ListBoxStep_SelectedIndexChanged(sender As Object, e As EventArgs) Handles ListBoxStep.SelectedIndexChanged
        If (_show IsNot Nothing) Then
            If (ListBoxScene.SelectedItems.Count <> 0) Then
                If (ListBoxStep.SelectedItems.Count <> 0) Then
                    Dim currentStep As Steps = _show.getSceneFromCounter(ListBoxScene.SelectedIndex, True).getStep(ListBoxStep.SelectedIndex)

                    For cnt As Integer = 0 To currentStep.ChannelsCount() - 1 Step 1
                        Dim currentTrackBar As TrackBar = _trackBarList.ElementAt(cnt)
                        currentTrackBar.Value = currentStep.Value(cnt)
                    Next

                    NumericUpDownFadeTime.Value = currentStep.getFadeTime() / 1000
                    NumericUpDownHoldTime.Value = currentStep.getHoldTime() / 1000
                End If
            End If
        End If
    End Sub

    Private Sub ButtonAddFadeHoldTime_Click(sender As Object, e As EventArgs) Handles ButtonAddFadeHoldTime.Click
        Dim fadeTime As Integer = NumericUpDownFadeTime.Value * 1000
        Dim holdTime As Integer = NumericUpDownHoldTime.Value * 1000    'Convert values in ms

        Dim currentScene As Scenes = _show.getSceneFromCounter(ListBoxScene.SelectedIndex, True)

        currentScene.getStep(ListBoxStep.SelectedIndex).setHoldTime(holdTime)
        currentScene.getStep(ListBoxStep.SelectedIndex).setFadeTime(fadeTime)

        updateListStep()
    End Sub

    Private Sub ButtonEcrireShow_Click(sender As Object, e As EventArgs) Handles ButtonWriteShow.Click
        If (_device.writeShow(_show)) Then
            MessageBox.Show(Me, "Show was written successfully!", "Succes")
        Else
            MessageBox.Show(Me, "Show was not properly written!" + vbNewLine + "XHL Error: " + LsHardDevKit.LsHardDevKit.getLastError().ToString(), "Fail")
        End If
    End Sub

    'Tab Finalization
    Private Sub buttonClose_Click(sender As Object, e As EventArgs) Handles ButtonClose.Click
        _timer.Stop()
        If (_device IsNot Nothing) Then
            _device.close()
            _dmxUniverse = Nothing
        End If

        ShowLive(False)

        ShowAutonome(Display.NONE)

        If (_show IsNot Nothing) Then
            'remove existing show
            _show.deleteShow()
            _show = Nothing

            'Clean GUI
            _trackBarList.Clear()
            _checkBoxList.Clear()
            TableLayoutPanel1.Controls.Clear()

            ListBoxScene.Items.Clear()
            ListBoxStep.Items.Clear()
        End If

        ButtonOpen.Enabled = True
        ButtonClose.Enabled = False

        TabList.SelectedTab = TabPage1
    End Sub

    Private Sub buttonUnloadDhdk_Click(sender As Object, e As EventArgs) Handles ButtonUnload.Click

        If (_dmxUniverse IsNot Nothing) Then
            buttonClose_Click(sender, e)
        End If

        _device = Nothing

        ButtonEnumerate.Enabled = False

        dic.Clear()
        combobox_Devices.SelectedIndex = -1
        combobox_Devices.DataSource = Nothing
        combobox_Devices.Enabled = False

        ButtonOpen.Enabled = False

        ButtonClose.Enabled = False

        ButtonUnload.Enabled = False

        LsHardDevKit.LsHardDevKit.deinit()
    End Sub

    'Refresh GUI

    'display == 0  ->  Disable all controls
    'display == 1  ->  Enable all controls
    'display == 2  ->  Enable 'demo show' and 'create show'
    'display == 3  ->  Enable all except 'write show', 'remove Scene' and 'remove Step' buttons
    'display == 5  ->  Enable all except 'remove Scene'
    'display == 7  ->  Enable all except 'add Scene'
    'display == 9  ->  Enable all except 'remove Step'
    'display == 11 ->  Enable all except 'add Step'
    Private Sub ShowAutonome(Optional ByVal mode As Integer = 1)
        '   Tab Stand Alone
        Dim display As Boolean = Convert.ToBoolean(mode And 1)

        ButtonWriteDemoShow.Enabled = display

        NumericUpDownNbChannels.Enabled = display
        ButtonCreateNewShow.Enabled = display

        ButtonAddScene.Enabled = display
        If (ListBoxScene.Items.Count = 1) Then
            ButtonRemoveScene.Enabled = False
        Else
            ButtonRemoveScene.Enabled = display
        End If

        ButtonAddStep.Enabled = display
        If (ListBoxStep.Items.Count = 1) Then
            ButtonRemoveStep.Enabled = False
        Else
            ButtonRemoveStep.Enabled = display
        End If

        ButtonAddPortTrigger.Enabled = display
        ButtonAddTimeTrigger.Enabled = display

        ListBoxScene.Enabled = display
        ListBoxStep.Enabled = display

        NumericUpDownFadeTime.Enabled = display
        NumericUpDownHoldTime.Enabled = display

        ButtonAddFadeHoldTime.Enabled = display

        ButtonWriteShow.Enabled = display

        If (_trackBarList.Count > 0) Then
            For Each trackBar In _trackBarList
                trackBar.Enabled = display
            Next
        End If

        If (_checkBoxList.Count > 0) Then
            For Each checkBox In _checkBoxList
                checkBox.Enabled = display
            Next
        End If

        Select Case mode
            Case 0
                NumericUpDownNbChannels.Value = 0
                NumericUpDownFadeTime.Value = 0
                NumericUpDownHoldTime.Value = 0

                ListBoxScene.ResetText()
                ListBoxStep.ResetText()

            Case 2
                ButtonWriteDemoShow.Enabled = True

                NumericUpDownNbChannels.Enabled = True
                ButtonCreateNewShow.Enabled = True

            Case 3
                ButtonRemoveScene.Enabled = False
                ButtonRemoveStep.Enabled = False

                NumericUpDownFadeTime.Enabled = False
                NumericUpDownHoldTime.Enabled = False
                ButtonAddFadeHoldTime.Enabled = False

                ButtonWriteShow.Enabled = False

                If (_trackBarList.Count > 0) Then
                    For Each trackBar In _trackBarList
                        trackBar.Enabled = False
                    Next
                End If

                If (_checkBoxList.Count > 0) Then
                    For Each checkBox In _checkBoxList
                        checkBox.Enabled = False
                    Next
                End If

            Case 5
                ButtonRemoveScene.Enabled = False
                ButtonAddScene.Enabled = True

            Case 7
                ButtonRemoveScene.Enabled = True
                ButtonAddScene.Enabled = False

            Case 9
                ButtonRemoveStep.Enabled = False
                ButtonAddStep.Enabled = True

            Case 11
                ButtonRemoveStep.Enabled = True
                ButtonAddStep.Enabled = False

        End Select
    End Sub

    Private Sub ShowLive(Optional ByVal display As Boolean = True)
        '   Tab Live
        If (Not display) Then
            numericUpDownUniverse.Value = 0
            numericUpDownDmxChannel.Value = 0
            trackBarDmxValue.Value = 0

            comboBoxButton.ResetText()
            LabelStatusButtons.Text = ""
        End If
        numericUpDownUniverse.Enabled = display

        radioButtonDmxOut.Checked = display
        radioButtonDmxOut.Enabled = display

        radioButtonDmxIn.Checked = display
        radioButtonDmxIn.Enabled = display

        numericUpDownDmxChannel.Enabled = display

        trackBarDmxValue.Enabled = display

        For cpt = 0 To 7 Step 1
            CheckBoxesGroup(cpt).Enabled = display
        Next

        comboBoxButton.Enabled = display
    End Sub

End Class