namespace LsHardDevKitDemo
{
    partial class Form1
    {
        /// <summary>
        /// Required designer variable.
        /// </summary>
        private System.ComponentModel.IContainer components = null;

        /// <summary>
        /// Clean up any resources being used.
        /// </summary>
        /// <param name="disposing">true if managed resources should be disposed; otherwise, false.</param>
        protected override void Dispose(bool disposing)
        {
            if (disposing && (components != null))
            {
                components.Dispose();
            }
            base.Dispose(disposing);
        }

        #region Windows Form Designer generated code

        /// <summary>
        /// Required method for Designer support - do not modify
        /// the contents of this method with the code editor.
        /// </summary>
        private void InitializeComponent()
        {
            this.buttonLoadDHDK = new System.Windows.Forms.Button();
            this.checkBoxDasUsb = new System.Windows.Forms.CheckBox();
            this.checkBoxDasNet = new System.Windows.Forms.CheckBox();
            this.checkBoxArtNet = new System.Windows.Forms.CheckBox();
            this.buttonEnumerate = new System.Windows.Forms.Button();
            this.label1 = new System.Windows.Forms.Label();
            this.comboBox1 = new System.Windows.Forms.ComboBox();
            this.label2 = new System.Windows.Forms.Label();
            this.buttonOpen = new System.Windows.Forms.Button();
            this.numericUpDownUniverse = new System.Windows.Forms.NumericUpDown();
            this.radioButtonDmxOut = new System.Windows.Forms.RadioButton();
            this.radioButtonDmxIn = new System.Windows.Forms.RadioButton();
            this.label4 = new System.Windows.Forms.Label();
            this.checkBox1 = new System.Windows.Forms.CheckBox();
            this.checkBox2 = new System.Windows.Forms.CheckBox();
            this.checkBox3 = new System.Windows.Forms.CheckBox();
            this.checkBox4 = new System.Windows.Forms.CheckBox();
            this.checkBox5 = new System.Windows.Forms.CheckBox();
            this.checkBox6 = new System.Windows.Forms.CheckBox();
            this.checkBox7 = new System.Windows.Forms.CheckBox();
            this.checkBox8 = new System.Windows.Forms.CheckBox();
            this.label5 = new System.Windows.Forms.Label();
            this.label6 = new System.Windows.Forms.Label();
            this.comboBoxButton = new System.Windows.Forms.ComboBox();
            this.labelButtonStatus = new System.Windows.Forms.Label();
            this.buttonClose = new System.Windows.Forms.Button();
            this.buttonUnloadDhdk = new System.Windows.Forms.Button();
            this.label7 = new System.Windows.Forms.Label();
            this.trackBarDmxValue = new System.Windows.Forms.TrackBar();
            this.label8 = new System.Windows.Forms.Label();
            this.numericUpDownDmxChannel = new System.Windows.Forms.NumericUpDown();
            this.label9 = new System.Windows.Forms.Label();
            this.label10 = new System.Windows.Forms.Label();
            this.label11 = new System.Windows.Forms.Label();
            this.label12 = new System.Windows.Forms.Label();
            this.label3 = new System.Windows.Forms.Label();
            this.label13 = new System.Windows.Forms.Label();
            this.label14 = new System.Windows.Forms.Label();
            this.label15 = new System.Windows.Forms.Label();
            this.label16 = new System.Windows.Forms.Label();
            this.linkLabel1 = new System.Windows.Forms.LinkLabel();
            ((System.ComponentModel.ISupportInitialize)(this.numericUpDownUniverse)).BeginInit();
            ((System.ComponentModel.ISupportInitialize)(this.trackBarDmxValue)).BeginInit();
            ((System.ComponentModel.ISupportInitialize)(this.numericUpDownDmxChannel)).BeginInit();
            this.SuspendLayout();
            // 
            // buttonLoadDHDK
            // 
            this.buttonLoadDHDK.Location = new System.Drawing.Point(184, 28);
            this.buttonLoadDHDK.Name = "buttonLoadDHDK";
            this.buttonLoadDHDK.Size = new System.Drawing.Size(129, 23);
            this.buttonLoadDHDK.TabIndex = 0;
            this.buttonLoadDHDK.Text = "Lodad DHDK";
            this.buttonLoadDHDK.UseVisualStyleBackColor = true;
            this.buttonLoadDHDK.Click += new System.EventHandler(this.button1_Click);
            // 
            // checkBoxDasUsb
            // 
            this.checkBoxDasUsb.AutoSize = true;
            this.checkBoxDasUsb.Checked = true;
            this.checkBoxDasUsb.CheckState = System.Windows.Forms.CheckState.Checked;
            this.checkBoxDasUsb.Location = new System.Drawing.Point(335, 33);
            this.checkBoxDasUsb.Name = "checkBoxDasUsb";
            this.checkBoxDasUsb.Size = new System.Drawing.Size(64, 17);
            this.checkBoxDasUsb.TabIndex = 1;
            this.checkBoxDasUsb.Text = "DasUsb";
            this.checkBoxDasUsb.UseVisualStyleBackColor = true;
            // 
            // checkBoxDasNet
            // 
            this.checkBoxDasNet.AutoSize = true;
            this.checkBoxDasNet.Checked = true;
            this.checkBoxDasNet.CheckState = System.Windows.Forms.CheckState.Checked;
            this.checkBoxDasNet.Location = new System.Drawing.Point(432, 33);
            this.checkBoxDasNet.Name = "checkBoxDasNet";
            this.checkBoxDasNet.Size = new System.Drawing.Size(62, 17);
            this.checkBoxDasNet.TabIndex = 2;
            this.checkBoxDasNet.Text = "DasNet";
            this.checkBoxDasNet.UseVisualStyleBackColor = true;
            // 
            // checkBoxArtNet
            // 
            this.checkBoxArtNet.AutoSize = true;
            this.checkBoxArtNet.Checked = true;
            this.checkBoxArtNet.CheckState = System.Windows.Forms.CheckState.Checked;
            this.checkBoxArtNet.Location = new System.Drawing.Point(519, 33);
            this.checkBoxArtNet.Name = "checkBoxArtNet";
            this.checkBoxArtNet.Size = new System.Drawing.Size(56, 17);
            this.checkBoxArtNet.TabIndex = 3;
            this.checkBoxArtNet.Text = "ArtNet";
            this.checkBoxArtNet.UseVisualStyleBackColor = true;
            // 
            // buttonEnumerate
            // 
            this.buttonEnumerate.Location = new System.Drawing.Point(184, 57);
            this.buttonEnumerate.Name = "buttonEnumerate";
            this.buttonEnumerate.Size = new System.Drawing.Size(436, 23);
            this.buttonEnumerate.TabIndex = 4;
            this.buttonEnumerate.Text = "Enumerate";
            this.buttonEnumerate.UseVisualStyleBackColor = true;
            this.buttonEnumerate.Click += new System.EventHandler(this.buttonEnumerate_Click_1);
            // 
            // label1
            // 
            this.label1.AutoSize = true;
            this.label1.Location = new System.Drawing.Point(8, 83);
            this.label1.Name = "label1";
            this.label1.Size = new System.Drawing.Size(109, 13);
            this.label1.TabIndex = 5;
            this.label1.Text = "Step 3: Pick a device";
            // 
            // comboBox1
            // 
            this.comboBox1.FormattingEnabled = true;
            this.comboBox1.Location = new System.Drawing.Point(184, 83);
            this.comboBox1.Name = "comboBox1";
            this.comboBox1.Size = new System.Drawing.Size(436, 21);
            this.comboBox1.TabIndex = 6;
            this.comboBox1.SelectedIndexChanged += new System.EventHandler(this.comboBox1_SelectedIndexChanged);
            // 
            // label2
            // 
            this.label2.AutoSize = true;
            this.label2.Location = new System.Drawing.Point(155, 109);
            this.label2.Name = "label2";
            this.label2.Size = new System.Drawing.Size(0, 13);
            this.label2.TabIndex = 7;
            // 
            // buttonOpen
            // 
            this.buttonOpen.Location = new System.Drawing.Point(184, 109);
            this.buttonOpen.Name = "buttonOpen";
            this.buttonOpen.Size = new System.Drawing.Size(436, 23);
            this.buttonOpen.TabIndex = 8;
            this.buttonOpen.Text = "Open";
            this.buttonOpen.UseVisualStyleBackColor = true;
            this.buttonOpen.Click += new System.EventHandler(this.buttonOpen_Click);
            // 
            // numericUpDownUniverse
            // 
            this.numericUpDownUniverse.Location = new System.Drawing.Point(335, 146);
            this.numericUpDownUniverse.Maximum = new decimal(new int[] {
            0,
            0,
            0,
            0});
            this.numericUpDownUniverse.Name = "numericUpDownUniverse";
            this.numericUpDownUniverse.Size = new System.Drawing.Size(285, 20);
            this.numericUpDownUniverse.TabIndex = 10;
            this.numericUpDownUniverse.ValueChanged += new System.EventHandler(this.numericUpDownUniverse_ValueChanged);
            // 
            // radioButtonDmxOut
            // 
            this.radioButtonDmxOut.AutoSize = true;
            this.radioButtonDmxOut.Location = new System.Drawing.Point(335, 173);
            this.radioButtonDmxOut.Name = "radioButtonDmxOut";
            this.radioButtonDmxOut.Size = new System.Drawing.Size(66, 17);
            this.radioButtonDmxOut.TabIndex = 11;
            this.radioButtonDmxOut.TabStop = true;
            this.radioButtonDmxOut.Text = "Dmx Out";
            this.radioButtonDmxOut.UseVisualStyleBackColor = true;
            this.radioButtonDmxOut.CheckedChanged += new System.EventHandler(this.radioButtonDmxOut_CheckedChanged);
            // 
            // radioButtonDmxIn
            // 
            this.radioButtonDmxIn.AutoSize = true;
            this.radioButtonDmxIn.Location = new System.Drawing.Point(445, 173);
            this.radioButtonDmxIn.Name = "radioButtonDmxIn";
            this.radioButtonDmxIn.Size = new System.Drawing.Size(58, 17);
            this.radioButtonDmxIn.TabIndex = 12;
            this.radioButtonDmxIn.TabStop = true;
            this.radioButtonDmxIn.Text = "Dmx In";
            this.radioButtonDmxIn.UseVisualStyleBackColor = true;
            this.radioButtonDmxIn.CheckedChanged += new System.EventHandler(this.radioButtonDmxIn_CheckedChanged);
            // 
            // label4
            // 
            this.label4.AutoSize = true;
            this.label4.Location = new System.Drawing.Point(8, 175);
            this.label4.Name = "label4";
            this.label4.Size = new System.Drawing.Size(141, 13);
            this.label4.TabIndex = 13;
            this.label4.Text = "Step 7: Send/Receive DMX";
            // 
            // checkBox1
            // 
            this.checkBox1.AutoSize = true;
            this.checkBox1.Location = new System.Drawing.Point(335, 325);
            this.checkBox1.Name = "checkBox1";
            this.checkBox1.Size = new System.Drawing.Size(15, 14);
            this.checkBox1.TabIndex = 14;
            this.checkBox1.UseVisualStyleBackColor = true;
            // 
            // checkBox2
            // 
            this.checkBox2.AutoSize = true;
            this.checkBox2.Location = new System.Drawing.Point(354, 325);
            this.checkBox2.Name = "checkBox2";
            this.checkBox2.Size = new System.Drawing.Size(15, 14);
            this.checkBox2.TabIndex = 15;
            this.checkBox2.UseVisualStyleBackColor = true;
            // 
            // checkBox3
            // 
            this.checkBox3.AutoSize = true;
            this.checkBox3.Location = new System.Drawing.Point(375, 325);
            this.checkBox3.Name = "checkBox3";
            this.checkBox3.Size = new System.Drawing.Size(15, 14);
            this.checkBox3.TabIndex = 16;
            this.checkBox3.UseVisualStyleBackColor = true;
            // 
            // checkBox4
            // 
            this.checkBox4.AutoSize = true;
            this.checkBox4.Location = new System.Drawing.Point(396, 325);
            this.checkBox4.Name = "checkBox4";
            this.checkBox4.Size = new System.Drawing.Size(15, 14);
            this.checkBox4.TabIndex = 17;
            this.checkBox4.UseVisualStyleBackColor = true;
            // 
            // checkBox5
            // 
            this.checkBox5.AutoSize = true;
            this.checkBox5.Location = new System.Drawing.Point(417, 325);
            this.checkBox5.Name = "checkBox5";
            this.checkBox5.Size = new System.Drawing.Size(15, 14);
            this.checkBox5.TabIndex = 18;
            this.checkBox5.UseVisualStyleBackColor = true;
            // 
            // checkBox6
            // 
            this.checkBox6.AutoSize = true;
            this.checkBox6.Location = new System.Drawing.Point(438, 325);
            this.checkBox6.Name = "checkBox6";
            this.checkBox6.Size = new System.Drawing.Size(15, 14);
            this.checkBox6.TabIndex = 19;
            this.checkBox6.UseVisualStyleBackColor = true;
            // 
            // checkBox7
            // 
            this.checkBox7.AutoSize = true;
            this.checkBox7.Location = new System.Drawing.Point(459, 325);
            this.checkBox7.Name = "checkBox7";
            this.checkBox7.Size = new System.Drawing.Size(15, 14);
            this.checkBox7.TabIndex = 20;
            this.checkBox7.UseVisualStyleBackColor = true;
            // 
            // checkBox8
            // 
            this.checkBox8.AutoSize = true;
            this.checkBox8.Location = new System.Drawing.Point(479, 325);
            this.checkBox8.Name = "checkBox8";
            this.checkBox8.Size = new System.Drawing.Size(15, 14);
            this.checkBox8.TabIndex = 21;
            this.checkBox8.UseVisualStyleBackColor = true;
            // 
            // label5
            // 
            this.label5.AutoSize = true;
            this.label5.Location = new System.Drawing.Point(181, 325);
            this.label5.Name = "label5";
            this.label5.Size = new System.Drawing.Size(38, 13);
            this.label5.TabIndex = 22;
            this.label5.Text = "IoPort:";
            // 
            // label6
            // 
            this.label6.AutoSize = true;
            this.label6.Location = new System.Drawing.Point(181, 354);
            this.label6.Name = "label6";
            this.label6.Size = new System.Drawing.Size(38, 13);
            this.label6.TabIndex = 23;
            this.label6.Text = "Button";
            // 
            // comboBoxButton
            // 
            this.comboBoxButton.FormattingEnabled = true;
            this.comboBoxButton.Location = new System.Drawing.Point(335, 351);
            this.comboBoxButton.Name = "comboBoxButton";
            this.comboBoxButton.Size = new System.Drawing.Size(121, 21);
            this.comboBoxButton.TabIndex = 24;
            // 
            // labelButtonStatus
            // 
            this.labelButtonStatus.AutoSize = true;
            this.labelButtonStatus.Location = new System.Drawing.Point(463, 358);
            this.labelButtonStatus.Name = "labelButtonStatus";
            this.labelButtonStatus.Size = new System.Drawing.Size(76, 13);
            this.labelButtonStatus.TabIndex = 25;
            this.labelButtonStatus.Text = "Not Supported";
            // 
            // buttonClose
            // 
            this.buttonClose.Location = new System.Drawing.Point(184, 386);
            this.buttonClose.Name = "buttonClose";
            this.buttonClose.Size = new System.Drawing.Size(436, 23);
            this.buttonClose.TabIndex = 26;
            this.buttonClose.Text = "Close";
            this.buttonClose.UseVisualStyleBackColor = true;
            this.buttonClose.Click += new System.EventHandler(this.buttonClose_Click);
            // 
            // buttonUnloadDhdk
            // 
            this.buttonUnloadDhdk.Location = new System.Drawing.Point(184, 416);
            this.buttonUnloadDhdk.Name = "buttonUnloadDhdk";
            this.buttonUnloadDhdk.Size = new System.Drawing.Size(436, 23);
            this.buttonUnloadDhdk.TabIndex = 27;
            this.buttonUnloadDhdk.Text = "Unload DHDK";
            this.buttonUnloadDhdk.UseVisualStyleBackColor = true;
            this.buttonUnloadDhdk.Click += new System.EventHandler(this.buttonUnloadDhdk_Click);
            // 
            // label7
            // 
            this.label7.AutoSize = true;
            this.label7.Location = new System.Drawing.Point(181, 201);
            this.label7.Name = "label7";
            this.label7.Size = new System.Drawing.Size(70, 13);
            this.label7.TabIndex = 28;
            this.label7.Text = "Pick Channel";
            // 
            // trackBarDmxValue
            // 
            this.trackBarDmxValue.Location = new System.Drawing.Point(335, 246);
            this.trackBarDmxValue.Maximum = 255;
            this.trackBarDmxValue.Name = "trackBarDmxValue";
            this.trackBarDmxValue.Size = new System.Drawing.Size(276, 45);
            this.trackBarDmxValue.TabIndex = 29;
            this.trackBarDmxValue.TickFrequency = 16;
            this.trackBarDmxValue.Value = 200;
            this.trackBarDmxValue.Scroll += new System.EventHandler(this.trackBarDmxValue_Scroll);
            // 
            // label8
            // 
            this.label8.AutoSize = true;
            this.label8.Location = new System.Drawing.Point(181, 246);
            this.label8.Name = "label8";
            this.label8.Size = new System.Drawing.Size(58, 13);
            this.label8.TabIndex = 30;
            this.label8.Text = "Dmx Value";
            // 
            // numericUpDownDmxChannel
            // 
            this.numericUpDownDmxChannel.Location = new System.Drawing.Point(335, 199);
            this.numericUpDownDmxChannel.Maximum = new decimal(new int[] {
            512,
            0,
            0,
            0});
            this.numericUpDownDmxChannel.Name = "numericUpDownDmxChannel";
            this.numericUpDownDmxChannel.Size = new System.Drawing.Size(285, 20);
            this.numericUpDownDmxChannel.TabIndex = 31;
            // 
            // label9
            // 
            this.label9.AutoSize = true;
            this.label9.Location = new System.Drawing.Point(8, 33);
            this.label9.Name = "label9";
            this.label9.Size = new System.Drawing.Size(102, 13);
            this.label9.TabIndex = 32;
            this.label9.Text = "Step 1: Load DHDK";
            // 
            // label10
            // 
            this.label10.AutoSize = true;
            this.label10.Location = new System.Drawing.Point(8, 62);
            this.label10.Name = "label10";
            this.label10.Size = new System.Drawing.Size(137, 13);
            this.label10.TabIndex = 33;
            this.label10.Text = "Step2: Enumerate Devices:";
            // 
            // label11
            // 
            this.label11.AutoSize = true;
            this.label11.Location = new System.Drawing.Point(8, 114);
            this.label11.Name = "label11";
            this.label11.Size = new System.Drawing.Size(78, 13);
            this.label11.TabIndex = 34;
            this.label11.Text = "Step 4: Open it";
            // 
            // label12
            // 
            this.label12.AutoSize = true;
            this.label12.Location = new System.Drawing.Point(8, 148);
            this.label12.Name = "label12";
            this.label12.Size = new System.Drawing.Size(128, 13);
            this.label12.TabIndex = 35;
            this.label12.Text = "Step 5: Select a Universe";
            // 
            // label3
            // 
            this.label3.AutoSize = true;
            this.label3.Location = new System.Drawing.Point(8, 326);
            this.label3.Name = "label3";
            this.label3.Size = new System.Drawing.Size(103, 13);
            this.label3.TabIndex = 36;
            this.label3.Text = "Step 8: Play With IO";
            // 
            // label13
            // 
            this.label13.AutoSize = true;
            this.label13.Location = new System.Drawing.Point(8, 354);
            this.label13.Name = "label13";
            this.label13.Size = new System.Drawing.Size(123, 13);
            this.label13.TabIndex = 37;
            this.label13.Text = "Step 9: Play With Button";
            // 
            // label14
            // 
            this.label14.AutoSize = true;
            this.label14.Location = new System.Drawing.Point(8, 391);
            this.label14.Name = "label14";
            this.label14.Size = new System.Drawing.Size(113, 13);
            this.label14.TabIndex = 38;
            this.label14.Text = "Step 10: Close Device";
            // 
            // label15
            // 
            this.label15.AutoSize = true;
            this.label15.Location = new System.Drawing.Point(8, 421);
            this.label15.Name = "label15";
            this.label15.Size = new System.Drawing.Size(151, 13);
            this.label15.TabIndex = 39;
            this.label15.Text = "Step 11: Unload Developer Kit";
            // 
            // label16
            // 
            this.label16.AutoSize = true;
            this.label16.Location = new System.Drawing.Point(11, 13);
            this.label16.Name = "label16";
            this.label16.Size = new System.Drawing.Size(93, 13);
            this.label16.TabIndex = 40;
            this.label16.Text = "Step 0: register to:";
            // 
            // linkLabel1
            // 
            this.linkLabel1.AutoSize = true;
            this.linkLabel1.Location = new System.Drawing.Point(184, 9);
            this.linkLabel1.Name = "linkLabel1";
            this.linkLabel1.Size = new System.Drawing.Size(181, 13);
            this.linkLabel1.TabIndex = 41;
            this.linkLabel1.TabStop = true;
            this.linkLabel1.Text = "www.dmxSoft.com/developerKit.html";
            // 
            // Form1
            // 
            this.AutoScaleDimensions = new System.Drawing.SizeF(6F, 13F);
            this.AutoScaleMode = System.Windows.Forms.AutoScaleMode.Font;
            this.ClientSize = new System.Drawing.Size(631, 468);
            this.Controls.Add(this.linkLabel1);
            this.Controls.Add(this.label16);
            this.Controls.Add(this.label15);
            this.Controls.Add(this.label14);
            this.Controls.Add(this.label13);
            this.Controls.Add(this.label3);
            this.Controls.Add(this.label12);
            this.Controls.Add(this.label11);
            this.Controls.Add(this.label10);
            this.Controls.Add(this.label9);
            this.Controls.Add(this.numericUpDownDmxChannel);
            this.Controls.Add(this.label8);
            this.Controls.Add(this.trackBarDmxValue);
            this.Controls.Add(this.label7);
            this.Controls.Add(this.buttonUnloadDhdk);
            this.Controls.Add(this.buttonClose);
            this.Controls.Add(this.labelButtonStatus);
            this.Controls.Add(this.comboBoxButton);
            this.Controls.Add(this.label6);
            this.Controls.Add(this.label5);
            this.Controls.Add(this.checkBox8);
            this.Controls.Add(this.checkBox7);
            this.Controls.Add(this.checkBox6);
            this.Controls.Add(this.checkBox5);
            this.Controls.Add(this.checkBox4);
            this.Controls.Add(this.checkBox3);
            this.Controls.Add(this.checkBox2);
            this.Controls.Add(this.checkBox1);
            this.Controls.Add(this.label4);
            this.Controls.Add(this.radioButtonDmxIn);
            this.Controls.Add(this.radioButtonDmxOut);
            this.Controls.Add(this.numericUpDownUniverse);
            this.Controls.Add(this.buttonOpen);
            this.Controls.Add(this.label2);
            this.Controls.Add(this.comboBox1);
            this.Controls.Add(this.label1);
            this.Controls.Add(this.buttonEnumerate);
            this.Controls.Add(this.checkBoxArtNet);
            this.Controls.Add(this.checkBoxDasNet);
            this.Controls.Add(this.checkBoxDasUsb);
            this.Controls.Add(this.buttonLoadDHDK);
            this.Name = "Form1";
            this.Text = "Form1";
            ((System.ComponentModel.ISupportInitialize)(this.numericUpDownUniverse)).EndInit();
            ((System.ComponentModel.ISupportInitialize)(this.trackBarDmxValue)).EndInit();
            ((System.ComponentModel.ISupportInitialize)(this.numericUpDownDmxChannel)).EndInit();
            this.ResumeLayout(false);
            this.PerformLayout();

        }

        #endregion

        private System.Windows.Forms.Button buttonLoadDHDK;
        private System.Windows.Forms.CheckBox checkBoxDasUsb;
        private System.Windows.Forms.CheckBox checkBoxDasNet;
        private System.Windows.Forms.CheckBox checkBoxArtNet;
        private System.Windows.Forms.Button buttonEnumerate;
        private System.Windows.Forms.Label label1;
        private System.Windows.Forms.ComboBox comboBox1;
        private System.Windows.Forms.Label label2;
        private System.Windows.Forms.Button buttonOpen;
        private System.Windows.Forms.NumericUpDown numericUpDownUniverse;
        private System.Windows.Forms.RadioButton radioButtonDmxOut;
        private System.Windows.Forms.RadioButton radioButtonDmxIn;
        private System.Windows.Forms.Label label4;
        private System.Windows.Forms.CheckBox checkBox1;
        private System.Windows.Forms.CheckBox checkBox2;
        private System.Windows.Forms.CheckBox checkBox3;
        private System.Windows.Forms.CheckBox checkBox4;
        private System.Windows.Forms.CheckBox checkBox5;
        private System.Windows.Forms.CheckBox checkBox6;
        private System.Windows.Forms.CheckBox checkBox7;
        private System.Windows.Forms.CheckBox checkBox8;
        private System.Windows.Forms.Label label5;
        private System.Windows.Forms.Label label6;
        private System.Windows.Forms.ComboBox comboBoxButton;
        private System.Windows.Forms.Label labelButtonStatus;
        private System.Windows.Forms.Button buttonClose;
        private System.Windows.Forms.Button buttonUnloadDhdk;
        private System.Windows.Forms.Label label7;
        private System.Windows.Forms.TrackBar trackBarDmxValue;
        private System.Windows.Forms.Label label8;
        private System.Windows.Forms.NumericUpDown numericUpDownDmxChannel;
        private System.Windows.Forms.Label label9;
        private System.Windows.Forms.Label label10;
        private System.Windows.Forms.Label label11;
        private System.Windows.Forms.Label label12;
        private System.Windows.Forms.Label label3;
        private System.Windows.Forms.Label label13;
        private System.Windows.Forms.Label label14;
        private System.Windows.Forms.Label label15;
        private System.Windows.Forms.Label label16;
        private System.Windows.Forms.LinkLabel linkLabel1;
    }
}

