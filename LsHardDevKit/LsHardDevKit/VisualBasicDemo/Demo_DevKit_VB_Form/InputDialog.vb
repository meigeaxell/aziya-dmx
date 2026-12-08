Imports System.Windows.Forms

Public Class InputDialog
    Protected _returnIndex As Integer

    Dim dic As Dictionary(Of Integer, String) = New Dictionary(Of Integer, String)()

    Public Overloads Function ShowDialog(ByVal title As String, ByVal label As String, ByVal values As List(Of String), ByRef result As Integer) As System.Windows.Forms.DialogResult

        Me.Text = title
        Label1.Text = label

        dic.Clear()

        For Each value In values
            If (Not dic.ContainsValue(value)) Then
                Dim stringList As String() = Split(value)
                Dim currentIndex As String = stringList.Last()
                If (value = "None") Then
                    dic.Add(0, value)
                ElseIf (stringList.First() = "Address") Then
                    dic.Add(Convert.ToInt32(currentIndex) + 8, value)
                Else
                    dic.Add(Convert.ToInt32(currentIndex), value)
                End If
            End If
        Next

        If (dic.Count > 0) Then
            ComboBox1.DataSource = New BindingSource(dic, Nothing)
            ComboBox1.DisplayMember = "Value"
            ComboBox1.ValueMember = "Key"
        End If

        ComboBox1.SelectedIndex = 0

        Me.ShowDialog()

        result = _returnIndex
        Return Me.DialogResult
    End Function

    Private Sub ComboBox1_SelectedIndexChanged(sender As Object, e As EventArgs) Handles ComboBox1.SelectedIndexChanged
        If (ComboBox1.SelectedItem IsNot Nothing) Then
            Dim SelectedObject As KeyValuePair(Of Integer, String) = ComboBox1.SelectedItem
            _returnIndex = SelectedObject.Key
        Else
            _returnIndex = -1
        End If
    End Sub

    Private Sub OK_Button_Click(ByVal sender As System.Object, ByVal e As System.EventArgs) Handles OK_Button.Click
        Me.DialogResult = System.Windows.Forms.DialogResult.OK
        Me.Close()
    End Sub

    Private Sub Cancel_Button_Click(ByVal sender As System.Object, ByVal e As System.EventArgs) Handles Cancel_Button.Click
        Me.DialogResult = System.Windows.Forms.DialogResult.Cancel
        _returnIndex = -1
        Me.Close()
    End Sub

End Class
