<Global.Microsoft.VisualBasic.CompilerServices.DesignerGenerated()> _
Partial Class TimeTrigger
    Inherits System.Windows.Forms.Form

    'Form remplace la méthode Dispose pour nettoyer la liste des composants.
    <System.Diagnostics.DebuggerNonUserCode()> _
    Protected Overrides Sub Dispose(ByVal disposing As Boolean)
        Try
            If disposing AndAlso components IsNot Nothing Then
                components.Dispose()
            End If
        Finally
            MyBase.Dispose(disposing)
        End Try
    End Sub

    'Requise par le Concepteur Windows Form
    Private components As System.ComponentModel.IContainer

    'REMARQUE : la procédure suivante est requise par le Concepteur Windows Form
    'Elle peut être modifiée à l'aide du Concepteur Windows Form.  
    'Ne la modifiez pas à l'aide de l'éditeur de code.
    <System.Diagnostics.DebuggerStepThrough()> _
    Private Sub InitializeComponent()
        Me.TableLayoutPanel1 = New System.Windows.Forms.TableLayoutPanel()
        Me.OK_Button = New System.Windows.Forms.Button()
        Me.Cancel_Button = New System.Windows.Forms.Button()
        Me.RadioButton_between2Days2HoursRepeat = New System.Windows.Forms.RadioButton()
        Me.RadioButton_eachDays2HoursRepeat = New System.Windows.Forms.RadioButton()
        Me.RadioButton_SpecificDayBetween2HoursRepeat = New System.Windows.Forms.RadioButton()
        Me.RadioButton_eachDaysSpecificHour = New System.Windows.Forms.RadioButton()
        Me.RadioButton_between2DaysSpecificHour = New System.Windows.Forms.RadioButton()
        Me.RadioButton_specificDaySpecificHour = New System.Windows.Forms.RadioButton()
        Me.Label1 = New System.Windows.Forms.Label()
        Me.aDay = New System.Windows.Forms.DateTimePicker()
        Me.fromDate = New System.Windows.Forms.DateTimePicker()
        Me.Label2 = New System.Windows.Forms.Label()
        Me.toDate = New System.Windows.Forms.DateTimePicker()
        Me.Label3 = New System.Windows.Forms.Label()
        Me.TableLayoutPanel2 = New System.Windows.Forms.TableLayoutPanel()
        Me.toHour = New System.Windows.Forms.DateTimePicker()
        Me.Label6 = New System.Windows.Forms.Label()
        Me.atTime = New System.Windows.Forms.DateTimePicker()
        Me.eachTime = New System.Windows.Forms.DateTimePicker()
        Me.Label7 = New System.Windows.Forms.Label()
        Me.Label5 = New System.Windows.Forms.Label()
        Me.Label4 = New System.Windows.Forms.Label()
        Me.fromHour = New System.Windows.Forms.DateTimePicker()
        Me.TableLayoutPanel3 = New System.Windows.Forms.TableLayoutPanel()
        Me.TableLayoutPanel1.SuspendLayout()
        Me.TableLayoutPanel2.SuspendLayout()
        Me.TableLayoutPanel3.SuspendLayout()
        Me.SuspendLayout()
        '
        'TableLayoutPanel1
        '
        Me.TableLayoutPanel1.Anchor = CType((System.Windows.Forms.AnchorStyles.Bottom Or System.Windows.Forms.AnchorStyles.Right), System.Windows.Forms.AnchorStyles)
        Me.TableLayoutPanel1.ColumnCount = 2
        Me.TableLayoutPanel1.ColumnStyles.Add(New System.Windows.Forms.ColumnStyle(System.Windows.Forms.SizeType.Percent, 50.0!))
        Me.TableLayoutPanel1.ColumnStyles.Add(New System.Windows.Forms.ColumnStyle(System.Windows.Forms.SizeType.Percent, 50.0!))
        Me.TableLayoutPanel1.Controls.Add(Me.OK_Button, 0, 0)
        Me.TableLayoutPanel1.Controls.Add(Me.Cancel_Button, 1, 0)
        Me.TableLayoutPanel1.Location = New System.Drawing.Point(422, 255)
        Me.TableLayoutPanel1.Margin = New System.Windows.Forms.Padding(3, 4, 3, 4)
        Me.TableLayoutPanel1.Name = "TableLayoutPanel1"
        Me.TableLayoutPanel1.RowCount = 1
        Me.TableLayoutPanel1.RowStyles.Add(New System.Windows.Forms.RowStyle(System.Windows.Forms.SizeType.Percent, 50.0!))
        Me.TableLayoutPanel1.Size = New System.Drawing.Size(170, 34)
        Me.TableLayoutPanel1.TabIndex = 0
        '
        'OK_Button
        '
        Me.OK_Button.Anchor = System.Windows.Forms.AnchorStyles.None
        Me.OK_Button.Location = New System.Drawing.Point(3, 4)
        Me.OK_Button.Margin = New System.Windows.Forms.Padding(3, 4, 3, 4)
        Me.OK_Button.Name = "OK_Button"
        Me.OK_Button.Size = New System.Drawing.Size(78, 26)
        Me.OK_Button.TabIndex = 0
        Me.OK_Button.Text = "OK"
        '
        'Cancel_Button
        '
        Me.Cancel_Button.Anchor = System.Windows.Forms.AnchorStyles.None
        Me.Cancel_Button.DialogResult = System.Windows.Forms.DialogResult.Cancel
        Me.Cancel_Button.Location = New System.Drawing.Point(88, 4)
        Me.Cancel_Button.Margin = New System.Windows.Forms.Padding(3, 4, 3, 4)
        Me.Cancel_Button.Name = "Cancel_Button"
        Me.Cancel_Button.Size = New System.Drawing.Size(78, 26)
        Me.Cancel_Button.TabIndex = 1
        Me.Cancel_Button.Text = "Cancel"
        '
        'RadioButton_between2Days2HoursRepeat
        '
        Me.RadioButton_between2Days2HoursRepeat.Anchor = System.Windows.Forms.AnchorStyles.Left
        Me.RadioButton_between2Days2HoursRepeat.AutoSize = True
        Me.RadioButton_between2Days2HoursRepeat.Checked = True
        Me.RadioButton_between2Days2HoursRepeat.Font = New System.Drawing.Font("Segoe UI", 12.0!, System.Drawing.FontStyle.Regular, System.Drawing.GraphicsUnit.Pixel, CType(0, Byte))
        Me.RadioButton_between2Days2HoursRepeat.Location = New System.Drawing.Point(3, 9)
        Me.RadioButton_between2Days2HoursRepeat.Margin = New System.Windows.Forms.Padding(3, 4, 3, 4)
        Me.RadioButton_between2Days2HoursRepeat.Name = "RadioButton_between2Days2HoursRepeat"
        Me.RadioButton_between2Days2HoursRepeat.Size = New System.Drawing.Size(229, 19)
        Me.RadioButton_between2Days2HoursRepeat.TabIndex = 1
        Me.RadioButton_between2Days2HoursRepeat.TabStop = True
        Me.RadioButton_between2Days2HoursRepeat.Text = "Between 2 days and 2 hours repeatedly"
        Me.RadioButton_between2Days2HoursRepeat.TextAlign = System.Drawing.ContentAlignment.MiddleCenter
        Me.RadioButton_between2Days2HoursRepeat.UseVisualStyleBackColor = True
        '
        'RadioButton_eachDays2HoursRepeat
        '
        Me.RadioButton_eachDays2HoursRepeat.Anchor = System.Windows.Forms.AnchorStyles.Left
        Me.RadioButton_eachDays2HoursRepeat.AutoSize = True
        Me.RadioButton_eachDays2HoursRepeat.Font = New System.Drawing.Font("Segoe UI", 12.0!, System.Drawing.FontStyle.Regular, System.Drawing.GraphicsUnit.Pixel, CType(0, Byte))
        Me.RadioButton_eachDays2HoursRepeat.Location = New System.Drawing.Point(3, 47)
        Me.RadioButton_eachDays2HoursRepeat.Margin = New System.Windows.Forms.Padding(3, 4, 3, 4)
        Me.RadioButton_eachDays2HoursRepeat.Name = "RadioButton_eachDays2HoursRepeat"
        Me.RadioButton_eachDays2HoursRepeat.Size = New System.Drawing.Size(225, 19)
        Me.RadioButton_eachDays2HoursRepeat.TabIndex = 2
        Me.RadioButton_eachDays2HoursRepeat.Text = "Each days between 2 hours repeatedly"
        Me.RadioButton_eachDays2HoursRepeat.TextAlign = System.Drawing.ContentAlignment.MiddleCenter
        Me.RadioButton_eachDays2HoursRepeat.UseVisualStyleBackColor = True
        '
        'RadioButton_SpecificDayBetween2HoursRepeat
        '
        Me.RadioButton_SpecificDayBetween2HoursRepeat.Anchor = System.Windows.Forms.AnchorStyles.Left
        Me.RadioButton_SpecificDayBetween2HoursRepeat.AutoSize = True
        Me.RadioButton_SpecificDayBetween2HoursRepeat.Font = New System.Drawing.Font("Segoe UI", 12.0!, System.Drawing.FontStyle.Regular, System.Drawing.GraphicsUnit.Pixel, CType(0, Byte))
        Me.RadioButton_SpecificDayBetween2HoursRepeat.Location = New System.Drawing.Point(3, 85)
        Me.RadioButton_SpecificDayBetween2HoursRepeat.Margin = New System.Windows.Forms.Padding(3, 4, 3, 4)
        Me.RadioButton_SpecificDayBetween2HoursRepeat.Name = "RadioButton_SpecificDayBetween2HoursRepeat"
        Me.RadioButton_SpecificDayBetween2HoursRepeat.Size = New System.Drawing.Size(236, 19)
        Me.RadioButton_SpecificDayBetween2HoursRepeat.TabIndex = 3
        Me.RadioButton_SpecificDayBetween2HoursRepeat.Text = "Specific day between 2 hours repeatedly"
        Me.RadioButton_SpecificDayBetween2HoursRepeat.TextAlign = System.Drawing.ContentAlignment.MiddleCenter
        Me.RadioButton_SpecificDayBetween2HoursRepeat.UseVisualStyleBackColor = True
        '
        'RadioButton_eachDaysSpecificHour
        '
        Me.RadioButton_eachDaysSpecificHour.Anchor = System.Windows.Forms.AnchorStyles.Left
        Me.RadioButton_eachDaysSpecificHour.AutoSize = True
        Me.RadioButton_eachDaysSpecificHour.Font = New System.Drawing.Font("Segoe UI", 12.0!, System.Drawing.FontStyle.Regular, System.Drawing.GraphicsUnit.Pixel, CType(0, Byte))
        Me.RadioButton_eachDaysSpecificHour.Location = New System.Drawing.Point(3, 123)
        Me.RadioButton_eachDaysSpecificHour.Margin = New System.Windows.Forms.Padding(3, 4, 3, 4)
        Me.RadioButton_eachDaysSpecificHour.Name = "RadioButton_eachDaysSpecificHour"
        Me.RadioButton_eachDaysSpecificHour.Size = New System.Drawing.Size(148, 19)
        Me.RadioButton_eachDaysSpecificHour.TabIndex = 4
        Me.RadioButton_eachDaysSpecificHour.Text = "Each days specific hour"
        Me.RadioButton_eachDaysSpecificHour.TextAlign = System.Drawing.ContentAlignment.MiddleCenter
        Me.RadioButton_eachDaysSpecificHour.UseVisualStyleBackColor = True
        '
        'RadioButton_between2DaysSpecificHour
        '
        Me.RadioButton_between2DaysSpecificHour.Anchor = System.Windows.Forms.AnchorStyles.Left
        Me.RadioButton_between2DaysSpecificHour.AutoSize = True
        Me.RadioButton_between2DaysSpecificHour.Font = New System.Drawing.Font("Segoe UI", 12.0!, System.Drawing.FontStyle.Regular, System.Drawing.GraphicsUnit.Pixel, CType(0, Byte))
        Me.RadioButton_between2DaysSpecificHour.Location = New System.Drawing.Point(3, 161)
        Me.RadioButton_between2DaysSpecificHour.Margin = New System.Windows.Forms.Padding(3, 4, 3, 4)
        Me.RadioButton_between2DaysSpecificHour.Name = "RadioButton_between2DaysSpecificHour"
        Me.RadioButton_between2DaysSpecificHour.Size = New System.Drawing.Size(199, 19)
        Me.RadioButton_between2DaysSpecificHour.TabIndex = 5
        Me.RadioButton_between2DaysSpecificHour.Text = "Between 2 days at a specific hour"
        Me.RadioButton_between2DaysSpecificHour.TextAlign = System.Drawing.ContentAlignment.MiddleCenter
        Me.RadioButton_between2DaysSpecificHour.UseVisualStyleBackColor = True
        '
        'RadioButton_specificDaySpecificHour
        '
        Me.RadioButton_specificDaySpecificHour.Anchor = System.Windows.Forms.AnchorStyles.Left
        Me.RadioButton_specificDaySpecificHour.AutoSize = True
        Me.RadioButton_specificDaySpecificHour.Font = New System.Drawing.Font("Segoe UI", 12.0!, System.Drawing.FontStyle.Regular, System.Drawing.GraphicsUnit.Pixel, CType(0, Byte))
        Me.RadioButton_specificDaySpecificHour.Location = New System.Drawing.Point(3, 200)
        Me.RadioButton_specificDaySpecificHour.Margin = New System.Windows.Forms.Padding(3, 4, 3, 4)
        Me.RadioButton_specificDaySpecificHour.Name = "RadioButton_specificDaySpecificHour"
        Me.RadioButton_specificDaySpecificHour.Size = New System.Drawing.Size(144, 19)
        Me.RadioButton_specificDaySpecificHour.TabIndex = 6
        Me.RadioButton_specificDaySpecificHour.Text = "Specific days and hour"
        Me.RadioButton_specificDaySpecificHour.TextAlign = System.Drawing.ContentAlignment.MiddleCenter
        Me.RadioButton_specificDaySpecificHour.UseVisualStyleBackColor = True
        '
        'Label1
        '
        Me.Label1.Anchor = System.Windows.Forms.AnchorStyles.Left
        Me.Label1.AutoSize = True
        Me.Label1.Location = New System.Drawing.Point(3, 8)
        Me.Label1.Name = "Label1"
        Me.Label1.Size = New System.Drawing.Size(43, 15)
        Me.Label1.TabIndex = 7
        Me.Label1.Text = "A day :"
        Me.Label1.TextAlign = System.Drawing.ContentAlignment.MiddleCenter
        '
        'aDay
        '
        Me.aDay.CustomFormat = ""
        Me.aDay.Format = System.Windows.Forms.DateTimePickerFormat.[Short]
        Me.aDay.Location = New System.Drawing.Point(78, 4)
        Me.aDay.Margin = New System.Windows.Forms.Padding(3, 4, 3, 4)
        Me.aDay.MinDate = New Date(2000, 1, 1, 0, 0, 0, 0)
        Me.aDay.Name = "aDay"
        Me.aDay.ShowUpDown = True
        Me.aDay.Size = New System.Drawing.Size(216, 23)
        Me.aDay.TabIndex = 9
        '
        'fromDate
        '
        Me.fromDate.Format = System.Windows.Forms.DateTimePickerFormat.[Short]
        Me.fromDate.Location = New System.Drawing.Point(78, 36)
        Me.fromDate.Margin = New System.Windows.Forms.Padding(3, 4, 3, 4)
        Me.fromDate.MinDate = New Date(2000, 1, 1, 0, 0, 0, 0)
        Me.fromDate.Name = "fromDate"
        Me.fromDate.ShowUpDown = True
        Me.fromDate.Size = New System.Drawing.Size(216, 23)
        Me.fromDate.TabIndex = 11
        '
        'Label2
        '
        Me.Label2.Anchor = System.Windows.Forms.AnchorStyles.Left
        Me.Label2.AutoSize = True
        Me.Label2.Location = New System.Drawing.Point(3, 40)
        Me.Label2.Name = "Label2"
        Me.Label2.Size = New System.Drawing.Size(63, 15)
        Me.Label2.TabIndex = 10
        Me.Label2.Text = "From day :"
        Me.Label2.TextAlign = System.Drawing.ContentAlignment.MiddleCenter
        '
        'toDate
        '
        Me.toDate.Format = System.Windows.Forms.DateTimePickerFormat.[Short]
        Me.toDate.Location = New System.Drawing.Point(78, 68)
        Me.toDate.Margin = New System.Windows.Forms.Padding(3, 4, 3, 4)
        Me.toDate.MinDate = New Date(2000, 1, 1, 0, 0, 0, 0)
        Me.toDate.Name = "toDate"
        Me.toDate.RightToLeft = System.Windows.Forms.RightToLeft.No
        Me.toDate.ShowUpDown = True
        Me.toDate.Size = New System.Drawing.Size(216, 23)
        Me.toDate.TabIndex = 13
        '
        'Label3
        '
        Me.Label3.Anchor = System.Windows.Forms.AnchorStyles.Left
        Me.Label3.AutoSize = True
        Me.Label3.Location = New System.Drawing.Point(3, 72)
        Me.Label3.Name = "Label3"
        Me.Label3.Size = New System.Drawing.Size(48, 15)
        Me.Label3.TabIndex = 12
        Me.Label3.Text = "To day :"
        Me.Label3.TextAlign = System.Drawing.ContentAlignment.MiddleCenter
        '
        'TableLayoutPanel2
        '
        Me.TableLayoutPanel2.ColumnCount = 2
        Me.TableLayoutPanel2.ColumnStyles.Add(New System.Windows.Forms.ColumnStyle())
        Me.TableLayoutPanel2.ColumnStyles.Add(New System.Windows.Forms.ColumnStyle(System.Windows.Forms.SizeType.Percent, 100.0!))
        Me.TableLayoutPanel2.Controls.Add(Me.toHour, 1, 4)
        Me.TableLayoutPanel2.Controls.Add(Me.Label6, 0, 4)
        Me.TableLayoutPanel2.Controls.Add(Me.atTime, 1, 6)
        Me.TableLayoutPanel2.Controls.Add(Me.eachTime, 1, 5)
        Me.TableLayoutPanel2.Controls.Add(Me.Label7, 0, 6)
        Me.TableLayoutPanel2.Controls.Add(Me.Label5, 0, 5)
        Me.TableLayoutPanel2.Controls.Add(Me.Label4, 0, 3)
        Me.TableLayoutPanel2.Controls.Add(Me.toDate, 1, 2)
        Me.TableLayoutPanel2.Controls.Add(Me.aDay, 1, 0)
        Me.TableLayoutPanel2.Controls.Add(Me.Label3, 0, 2)
        Me.TableLayoutPanel2.Controls.Add(Me.Label2, 0, 1)
        Me.TableLayoutPanel2.Controls.Add(Me.fromDate, 1, 1)
        Me.TableLayoutPanel2.Controls.Add(Me.Label1, 0, 0)
        Me.TableLayoutPanel2.Controls.Add(Me.fromHour, 1, 3)
        Me.TableLayoutPanel2.Location = New System.Drawing.Point(295, 14)
        Me.TableLayoutPanel2.Margin = New System.Windows.Forms.Padding(3, 4, 3, 4)
        Me.TableLayoutPanel2.Name = "TableLayoutPanel2"
        Me.TableLayoutPanel2.RowCount = 7
        Me.TableLayoutPanel2.RowStyles.Add(New System.Windows.Forms.RowStyle(System.Windows.Forms.SizeType.Percent, 14.28571!))
        Me.TableLayoutPanel2.RowStyles.Add(New System.Windows.Forms.RowStyle(System.Windows.Forms.SizeType.Percent, 14.28571!))
        Me.TableLayoutPanel2.RowStyles.Add(New System.Windows.Forms.RowStyle(System.Windows.Forms.SizeType.Percent, 14.28571!))
        Me.TableLayoutPanel2.RowStyles.Add(New System.Windows.Forms.RowStyle(System.Windows.Forms.SizeType.Percent, 14.28571!))
        Me.TableLayoutPanel2.RowStyles.Add(New System.Windows.Forms.RowStyle(System.Windows.Forms.SizeType.Percent, 14.28571!))
        Me.TableLayoutPanel2.RowStyles.Add(New System.Windows.Forms.RowStyle(System.Windows.Forms.SizeType.Percent, 14.28571!))
        Me.TableLayoutPanel2.RowStyles.Add(New System.Windows.Forms.RowStyle(System.Windows.Forms.SizeType.Percent, 14.28571!))
        Me.TableLayoutPanel2.Size = New System.Drawing.Size(297, 228)
        Me.TableLayoutPanel2.TabIndex = 14
        '
        'toHour
        '
        Me.toHour.Format = System.Windows.Forms.DateTimePickerFormat.Time
        Me.toHour.Location = New System.Drawing.Point(78, 131)
        Me.toHour.MinDate = New Date(2000, 1, 1, 0, 0, 0, 0)
        Me.toHour.Name = "toHour"
        Me.toHour.ShowUpDown = True
        Me.toHour.Size = New System.Drawing.Size(216, 23)
        Me.toHour.TabIndex = 23
        '
        'Label6
        '
        Me.Label6.Anchor = System.Windows.Forms.AnchorStyles.Left
        Me.Label6.AutoSize = True
        Me.Label6.Location = New System.Drawing.Point(3, 136)
        Me.Label6.Name = "Label6"
        Me.Label6.Size = New System.Drawing.Size(54, 15)
        Me.Label6.TabIndex = 20
        Me.Label6.Text = "To hour :"
        Me.Label6.TextAlign = System.Drawing.ContentAlignment.MiddleCenter
        '
        'atTime
        '
        Me.atTime.Format = System.Windows.Forms.DateTimePickerFormat.Time
        Me.atTime.Location = New System.Drawing.Point(78, 195)
        Me.atTime.MinDate = New Date(2000, 1, 1, 0, 0, 0, 0)
        Me.atTime.Name = "atTime"
        Me.atTime.ShowUpDown = True
        Me.atTime.Size = New System.Drawing.Size(216, 23)
        Me.atTime.TabIndex = 22
        '
        'eachTime
        '
        Me.eachTime.Format = System.Windows.Forms.DateTimePickerFormat.Time
        Me.eachTime.Location = New System.Drawing.Point(78, 163)
        Me.eachTime.MinDate = New Date(2000, 1, 1, 0, 0, 0, 0)
        Me.eachTime.Name = "eachTime"
        Me.eachTime.ShowUpDown = True
        Me.eachTime.Size = New System.Drawing.Size(216, 23)
        Me.eachTime.TabIndex = 20
        '
        'Label7
        '
        Me.Label7.Anchor = System.Windows.Forms.AnchorStyles.Left
        Me.Label7.AutoSize = True
        Me.Label7.Location = New System.Drawing.Point(3, 202)
        Me.Label7.Name = "Label7"
        Me.Label7.Size = New System.Drawing.Size(25, 15)
        Me.Label7.TabIndex = 21
        Me.Label7.Text = "At :"
        Me.Label7.TextAlign = System.Drawing.ContentAlignment.MiddleCenter
        '
        'Label5
        '
        Me.Label5.Anchor = System.Windows.Forms.AnchorStyles.Left
        Me.Label5.AutoSize = True
        Me.Label5.Location = New System.Drawing.Point(3, 168)
        Me.Label5.Name = "Label5"
        Me.Label5.Size = New System.Drawing.Size(38, 15)
        Me.Label5.TabIndex = 19
        Me.Label5.Text = "Each :"
        Me.Label5.TextAlign = System.Drawing.ContentAlignment.MiddleCenter
        '
        'Label4
        '
        Me.Label4.Anchor = System.Windows.Forms.AnchorStyles.Left
        Me.Label4.AutoSize = True
        Me.Label4.Location = New System.Drawing.Point(3, 104)
        Me.Label4.Name = "Label4"
        Me.Label4.Size = New System.Drawing.Size(69, 15)
        Me.Label4.TabIndex = 17
        Me.Label4.Text = "From hour :"
        Me.Label4.TextAlign = System.Drawing.ContentAlignment.MiddleCenter
        '
        'fromHour
        '
        Me.fromHour.Format = System.Windows.Forms.DateTimePickerFormat.Time
        Me.fromHour.Location = New System.Drawing.Point(78, 99)
        Me.fromHour.MinDate = New Date(2000, 1, 1, 0, 0, 0, 0)
        Me.fromHour.Name = "fromHour"
        Me.fromHour.ShowUpDown = True
        Me.fromHour.Size = New System.Drawing.Size(216, 23)
        Me.fromHour.TabIndex = 18
        '
        'TableLayoutPanel3
        '
        Me.TableLayoutPanel3.ColumnCount = 1
        Me.TableLayoutPanel3.ColumnStyles.Add(New System.Windows.Forms.ColumnStyle())
        Me.TableLayoutPanel3.Controls.Add(Me.RadioButton_between2Days2HoursRepeat, 0, 0)
        Me.TableLayoutPanel3.Controls.Add(Me.RadioButton_eachDays2HoursRepeat, 0, 1)
        Me.TableLayoutPanel3.Controls.Add(Me.RadioButton_specificDaySpecificHour, 0, 5)
        Me.TableLayoutPanel3.Controls.Add(Me.RadioButton_SpecificDayBetween2HoursRepeat, 0, 2)
        Me.TableLayoutPanel3.Controls.Add(Me.RadioButton_between2DaysSpecificHour, 0, 4)
        Me.TableLayoutPanel3.Controls.Add(Me.RadioButton_eachDaysSpecificHour, 0, 3)
        Me.TableLayoutPanel3.Location = New System.Drawing.Point(12, 13)
        Me.TableLayoutPanel3.Margin = New System.Windows.Forms.Padding(3, 4, 3, 4)
        Me.TableLayoutPanel3.Name = "TableLayoutPanel3"
        Me.TableLayoutPanel3.RowCount = 6
        Me.TableLayoutPanel3.RowStyles.Add(New System.Windows.Forms.RowStyle(System.Windows.Forms.SizeType.Percent, 16.66667!))
        Me.TableLayoutPanel3.RowStyles.Add(New System.Windows.Forms.RowStyle(System.Windows.Forms.SizeType.Percent, 16.66667!))
        Me.TableLayoutPanel3.RowStyles.Add(New System.Windows.Forms.RowStyle(System.Windows.Forms.SizeType.Percent, 16.66667!))
        Me.TableLayoutPanel3.RowStyles.Add(New System.Windows.Forms.RowStyle(System.Windows.Forms.SizeType.Percent, 16.66667!))
        Me.TableLayoutPanel3.RowStyles.Add(New System.Windows.Forms.RowStyle(System.Windows.Forms.SizeType.Percent, 16.66667!))
        Me.TableLayoutPanel3.RowStyles.Add(New System.Windows.Forms.RowStyle(System.Windows.Forms.SizeType.Percent, 16.66667!))
        Me.TableLayoutPanel3.Size = New System.Drawing.Size(249, 229)
        Me.TableLayoutPanel3.TabIndex = 15
        '
        'TimeTrigger
        '
        Me.AcceptButton = Me.OK_Button
        Me.AutoScaleDimensions = New System.Drawing.SizeF(7.0!, 15.0!)
        Me.AutoScaleMode = System.Windows.Forms.AutoScaleMode.Font
        Me.CancelButton = Me.Cancel_Button
        Me.ClientSize = New System.Drawing.Size(607, 302)
        Me.Controls.Add(Me.TableLayoutPanel3)
        Me.Controls.Add(Me.TableLayoutPanel2)
        Me.Controls.Add(Me.TableLayoutPanel1)
        Me.Font = New System.Drawing.Font("Segoe UI", 12.0!, System.Drawing.FontStyle.Regular, System.Drawing.GraphicsUnit.Pixel, CType(0, Byte))
        Me.FormBorderStyle = System.Windows.Forms.FormBorderStyle.FixedDialog
        Me.Margin = New System.Windows.Forms.Padding(3, 4, 3, 4)
        Me.MaximizeBox = False
        Me.MinimizeBox = False
        Me.Name = "TimeTrigger"
        Me.ShowInTaskbar = False
        Me.StartPosition = System.Windows.Forms.FormStartPosition.CenterParent
        Me.Text = "timeTrigger"
        Me.TableLayoutPanel1.ResumeLayout(False)
        Me.TableLayoutPanel2.ResumeLayout(False)
        Me.TableLayoutPanel2.PerformLayout()
        Me.TableLayoutPanel3.ResumeLayout(False)
        Me.TableLayoutPanel3.PerformLayout()
        Me.ResumeLayout(False)

    End Sub
    Friend WithEvents TableLayoutPanel1 As System.Windows.Forms.TableLayoutPanel
    Friend WithEvents OK_Button As System.Windows.Forms.Button
    Friend WithEvents Cancel_Button As System.Windows.Forms.Button
    Friend WithEvents RadioButton_between2Days2HoursRepeat As System.Windows.Forms.RadioButton
    Friend WithEvents RadioButton_eachDays2HoursRepeat As System.Windows.Forms.RadioButton
    Friend WithEvents RadioButton_SpecificDayBetween2HoursRepeat As System.Windows.Forms.RadioButton
    Friend WithEvents RadioButton_eachDaysSpecificHour As System.Windows.Forms.RadioButton
    Friend WithEvents RadioButton_between2DaysSpecificHour As System.Windows.Forms.RadioButton
    Friend WithEvents RadioButton_specificDaySpecificHour As System.Windows.Forms.RadioButton
    Friend WithEvents Label1 As System.Windows.Forms.Label
    Friend WithEvents aDay As System.Windows.Forms.DateTimePicker
    Friend WithEvents fromDate As System.Windows.Forms.DateTimePicker
    Friend WithEvents Label2 As System.Windows.Forms.Label
    Friend WithEvents toDate As System.Windows.Forms.DateTimePicker
    Friend WithEvents Label3 As System.Windows.Forms.Label
    Friend WithEvents TableLayoutPanel2 As System.Windows.Forms.TableLayoutPanel
    Friend WithEvents TableLayoutPanel3 As System.Windows.Forms.TableLayoutPanel
    Friend WithEvents Label4 As System.Windows.Forms.Label
    Friend WithEvents toHour As System.Windows.Forms.DateTimePicker
    Friend WithEvents Label6 As System.Windows.Forms.Label
    Friend WithEvents atTime As System.Windows.Forms.DateTimePicker
    Friend WithEvents eachTime As System.Windows.Forms.DateTimePicker
    Friend WithEvents Label7 As System.Windows.Forms.Label
    Friend WithEvents Label5 As System.Windows.Forms.Label
    Friend WithEvents fromHour As System.Windows.Forms.DateTimePicker

End Class
