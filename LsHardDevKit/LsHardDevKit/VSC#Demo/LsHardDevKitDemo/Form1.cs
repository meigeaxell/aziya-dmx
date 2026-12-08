using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Data;
using System.Drawing;
using System.Linq;
using System.Text;
using System.Windows.Forms;
using System.Timers;
using System.Diagnostics;

using LsHardDevKit;



namespace LsHardDevKitDemo
{
    using LsHardDevKit;

    public partial class Form1 : Form
    {
        private Device _device;
        private DmxUniverse _dmxUniverse;
        private System.Timers.Timer _timer;
        private byte[] _dmxBuffer;

        public Form1()
        {
            InitializeComponent();

            _timer = new System.Timers.Timer(40); //every 40ms, 25Hz
            _timer.Elapsed += new ElapsedEventHandler(OnTimedEvent);
            _dmxBuffer = new byte[512];


        }

        private void button1_Click(object sender, EventArgs e)
        {
            //--Step1 : load DHDK
            LsHardDevKit.Protocols protocol = 0;
            if (checkBoxDasUsb.Checked)
                protocol |= LsHardDevKit.Protocols.DASUSB;
            if (checkBoxDasNet.Checked)
                protocol |= LsHardDevKit.Protocols.DASNET;
            if (checkBoxArtNet.Checked)
                protocol |= LsHardDevKit.Protocols.ARTNET;

            LsHardDevKit.init(protocol, "VisualC#Demo");
        }

        Dictionary<Device, string> dic = new Dictionary<Device, string>();

        private void buttonEnumerate_Click_1(object sender, EventArgs e)
        {
            dic.Clear();
            comboBox1.SelectedIndex = -1;
            comboBox1.Refresh();
            _device = null; //new enumeration invalidate all previous used device

            //-- Step 2: Enumerate
            if (!LsHardDevKit.enumerate())
            {
                MessageBox.Show("Error Enumerate: " + LsHardDevKit.getLastError());
                return;
            }

            //--Build the list of device            
            for (uint cpt = 0; cpt < LsHardDevKit.getDeviceCount(); cpt++)
            {
                String itemStr = String.Empty;
                Device device = LsHardDevKit.getDevice(cpt);

                LsHardDevKit.Protocols protocol = device.getProtocol();
                switch (protocol)
                {
                    case LsHardDevKit.Protocols.DASUSB:
                        itemStr += "[DASUSB] ";
                        break;
                    case LsHardDevKit.Protocols.DASNET:
                        itemStr += "[DASNET] ";
                        break;
                    case LsHardDevKit.Protocols.ARTNET:
                        itemStr += "[ARTNET] ";
                        break;
                    default:
                        itemStr += "[UNKOWN] ";
                        break;
                }

                string deviceTypeName = String.Empty;
                if (device.getTypeName(out deviceTypeName))
                {
                    itemStr += deviceTypeName;
                }

                String deviceName = String.Empty;
                if (device.getName(out deviceName))
                {
                    itemStr += " - ";
                    itemStr += deviceName;
                }

                uint sn = device.getSerial();
                if (sn != LsHardDevKit.UINT_ERROR)
                {
                    itemStr += " [" + sn.ToString() + "]";
                }

                dic.Add(device, itemStr);
            }

            if (dic.Count() > 0)
            {
                comboBox1.DataSource = new BindingSource(dic, null);
                comboBox1.DisplayMember = "Value";
                comboBox1.ValueMember = "Key";
            }

            
        }

        private void comboBox1_SelectedIndexChanged(object sender, EventArgs e)
        {
            // Get combobox selection (in handler)
            if (comboBox1.SelectedItem != null)
                _device = ((KeyValuePair<Device, string>)comboBox1.SelectedItem).Key;
            else
                _device = null;
        }


        //--Step 4: open the device
        private void buttonOpen_Click(object sender, EventArgs e)
        {
            if (!_device.openDevice())
            {
                MessageBox.Show("Error Open: " + LsHardDevKit.getLastError());
            }
            else
            {
                //-- prepare Step 5
                uint universeCount = _device.getDmxUniverseCount();
                if (universeCount == LsHardDevKit.UINT_ERROR)
                {
                    MessageBox.Show("An error occurred while getting universe count\n Error No:" + LsHardDevKit.getLastError());
                }
                else if (universeCount == 0)
                {
                    radioButtonDmxOut.Enabled = false;
                    radioButtonDmxIn.Enabled = false;
                    numericUpDownDmxChannel.Enabled = false;
                    trackBarDmxValue.Enabled = false;
                    numericUpDownUniverse.Maximum = 0;
                }
                else
                {

                    radioButtonDmxOut.Enabled = true;
                    radioButtonDmxIn.Enabled = true;
                    numericUpDownDmxChannel.Enabled = true;
                    trackBarDmxValue.Enabled = true;
                    numericUpDownUniverse.Maximum = universeCount - 1;
                }

                //-- prepare step 9
                uint btCount = _device.getButtonCount();
                if (btCount == LsHardDevKit.UINT_ERROR)
                {
                    if (LsHardDevKit.getLastError() != LsHardDevKit.ErrorCode.XHL_Error_XHL_FunctionalityNotSupportedByDevice)
                    {
                        MessageBox.Show("An error occurred while getting button count\n Error No: %1" + LsHardDevKit.getLastError());
                    }
                    else
                    {
                        labelButtonStatus.Text = "Not Supported";
                    }
                    comboBoxButton.Enabled = false;
                }
                else if (btCount == 0)
                {
                    comboBoxButton.Enabled = false;
                }
                else
                {
                    comboBoxButton.Enabled = true;
                    comboBoxButton.Items.Clear();
                    for (uint cpt = 0; cpt < btCount; cpt++)
                    {
                        String itemStr;
                        if (_device.getButtonName(cpt, out itemStr))
                        {
                            comboBoxButton.Items.Add(itemStr);
                        }
                        else
                        {
                            comboBoxButton.Items.Add("Button " + cpt);
                        }

                    }
                }


                //-- prepare timer for step 7, 8, 9
                _timer.Start();
                numericUpDownUniverse.Value = 0;
                numericUpDownUniverse_ValueChanged(sender, e);
            }
        }



        //--Step5: pick a universe
        private void numericUpDownUniverse_ValueChanged(object sender, EventArgs e)
        {
            _dmxUniverse = _device.getDmxUnivers((uint)numericUpDownUniverse.Value);
            if (_dmxUniverse == null)
            {
                MessageBox.Show("An error occurred while chosing a universe\n Error No: %1" + LsHardDevKit.getLastError());
            }
            else
            {
                DmxUniverse.WorkingMode univFeature = _dmxUniverse.getSuportedFeatures();


                radioButtonDmxIn.Enabled = (univFeature.HasFlag(DmxUniverse.WorkingMode.DmxIn));
                radioButtonDmxOut.Enabled = (univFeature.HasFlag(DmxUniverse.WorkingMode.DmxOut));

                radioButtonDmxOut.Checked = radioButtonDmxOut.Enabled;
                if (!radioButtonDmxOut.Checked)
                    radioButtonDmxIn.Checked = radioButtonDmxIn.Enabled;

            }
        }



        // Specify what you want to happen when the Elapsed event is 
        // raised.


        //-- step6:

        private void radioButtonDmxOut_CheckedChanged(object sender, EventArgs e)
        {

            if (radioButtonDmxOut.Checked)
                if (_dmxUniverse != null)
                    _dmxUniverse.configureAs(DmxUniverse.WorkingMode.DmxOut);
        }

        private void radioButtonDmxIn_CheckedChanged(object sender, EventArgs e)
        {
            if (radioButtonDmxIn.Checked)
                if (_dmxUniverse != null)
                    _dmxUniverse.configureAs(DmxUniverse.WorkingMode.DmxIn);
        }

        //-- step 7: play with DMX:

        private void trackBarDmxValue_Scroll(object sender, EventArgs e)
        {

            if (radioButtonDmxOut.Checked)
            {
                //we are sending: update DmxBuffer form UI
                int iChanel = (int)numericUpDownDmxChannel.Value;
                if (iChanel >= 0 && iChanel <= _dmxBuffer.Length)
                    _dmxBuffer[iChanel] = (byte)trackBarDmxValue.Value;
            }
        }

        private void OnTimedEvent(object source, ElapsedEventArgs e)
        {



            if (_dmxUniverse != null)
            {

                if (radioButtonDmxOut.Checked)
                {
                    //we are sending
                    if (_dmxUniverse.sendDmx(_dmxBuffer))
                    {
                        //MANAGE ERROR
                    }
                }

                if (radioButtonDmxIn.Checked)
                {
                    //we are receving
                    if (_dmxUniverse.receveivDmx(ref _dmxBuffer))
                    {
                        //update UI from DMX buffer
                        Invoke((Action)delegate()
                        { /* update UI */

                            int iChanel = (int)numericUpDownDmxChannel.Value;
                            if (iChanel >= 0 && iChanel <= _dmxBuffer.Length)
                            {
                                trackBarDmxValue.Value = _dmxBuffer[iChanel];
                            }
                        });

                    }
                    else
                    {
                        Invoke((Action)delegate()
                        {//manage error!
                            Console.WriteLine("An error occure when receiving dmx" + LsHardDevKit.getLastError());
                        });
                    }
                }
            }

            //--Step 8: Play With IO

            uint port = _device.getPort();
            if (port != LsHardDevKit.UINT_ERROR)
            {
                Invoke((Action)delegate()
                { /* update UI */
                    checkBox1.Checked = (port & (1 << 0)) > 0;
                    checkBox2.Checked = (port & (1 << 1)) > 0;
                    checkBox3.Checked = (port & (1 << 2)) > 0;
                    checkBox4.Checked = (port & (1 << 3)) > 0;
                    checkBox5.Checked = (port & (1 << 4)) > 0;
                    checkBox6.Checked = (port & (1 << 5)) > 0;
                    checkBox7.Checked = (port & (1 << 6)) > 0;
                    checkBox8.Checked = (port & (1 << 7)) > 0;
                });
            }


            //-- Step 9 play with Button

            
            Invoke((Action)delegate()
             { /* update UI */
                 int i = comboBoxButton.SelectedIndex;
                  if (i != -1)
                  {
                     uint btState = _device.getButtonState((uint)i);

                     switch (btState)
                     {

                         case LsHardDevKit.UINT_ERROR:
                             labelButtonStatus.Text = "Error No: %1" + LsHardDevKit.getLastError();
                             break;
                         case 0:
                             labelButtonStatus.Text = "Leave";
                             break;
                         case 1:
                             labelButtonStatus.Text = "Pressed";
                             break;
                         default:
                             //unmanaged state?
                             Debug.Assert(false);
                             break;
                     }
                 }
             });
        }

        private void buttonClose_Click(object sender, EventArgs e)
        {
            _timer.Stop();
            if (_device != null)
            { 
                _device.close();
                _dmxUniverse = null;
            }
        }

        private void buttonUnloadDhdk_Click(object sender, EventArgs e)
        {
            LsHardDevKit.deinit();
        }

    }



}





