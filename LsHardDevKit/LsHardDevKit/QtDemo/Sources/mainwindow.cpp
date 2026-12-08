/**
 * This C file is an example of use of the XHL wrapper
 * It shows how to use and give some idea of how it works.
 *
 * @file mainwindow.cpp
 * @version 1.0
 * @author Beziers la Fosse Thibault
 * @date 20/07/2016
 * @copyright www.nicolaudie.com 2016. All rights reserved.
 *
 */

#include "mainwindow.h"
#include "ui_mainwindow.h"
#include <QSignalMapper>
#include <QMessageBox>
#include <QInputDialog>
#include "timetrigger.h"

 


//constructor
MainWindow::MainWindow(QWidget *parent) :
    QMainWindow(parent),
    ui(new Ui::MainWindow),
    _hDevice(DHDK_INVALID_HANDLE),
    _hDmxUniverse(DHDK_INVALID_HANDLE)
{
    ui->setupUi(this); //launch the window construction

    memset(_dmxBuffer, 0, sizeof(_dmxBuffer));//initialization of _dmxBuffer
    connect(&_timer, SIGNAL(timeout()), this, SLOT(update())); //Makes all button connections

    //initialise the StandALone view
    toggleStandAloneView(false);
}

//destructor
MainWindow::~MainWindow()
{
    delete ui;
}



//==============================================================================================================//
//==========================================  PRIVATE FUNCTION =================================================//
//==============================================================================================================//

/*!
  * \brief Erase and clean list scene and step and sliders of standAloneView
  */
void MainWindow::initNewStandAloneShow()
{
    for (DHDK_UINT i = 0; i < _channelsForCreateShow; i++) {
        delete arraySlidersChannel[i];
        delete arrayCheckBoxChannel[i];
    }


    ui->listStep->clear();
    ui->listScene->clear();

}


/*!
  * \brief Update StandAlone view
  */
void MainWindow::toggleStandAloneView(bool showView)
{
    if (showView) {
        ui->horizontalSlider_channels->setMaximum(DHDK_getMaxStandAloneChannels(_hDevice));
        ui->page_StandAlone->show();
    } else {
        ui->page_StandAlone->hide();
    }

}


/*!
  * \brief Get the Step of current scene and update the list step view
  */
void MainWindow::updateListStep()
{

    // REFRESH
    ui->listStep->clear();                              //empty the current list
    unsigned int countStep = DHDK_getCountStep(
                                 _sceneSelected);       //get the number of step in the current scene

    for (DHDK_UINT i = 0; i < countStep;
            i++) {                                      //display list of step
        DHDK_UINT hStep = DHDK_getStep(i, _sceneSelected);
        QListWidgetItem *temp = new QListWidgetItem(
            ui->listStep);                              //display it in the list step ui

        temp->setText(
            QString("Step %1, fade : %2s, hold : %3s")  //add text with information fadeTime and holdTime
            .arg(hStep)
            .arg((int)DHDK_getFadeTime(hStep) / MILISECOND_IN_SECOND)
            .arg((int)DHDK_getHoldTime(hStep) / MILISECOND_IN_SECOND));
        temp->setData(Qt::UserRole,      QVariant((uint)
                      hStep));                          //add data to pass when it's selected
        ui->listStep->addItem(temp);
    }
}
/*!
  * \brief Get the list scene of the show and update the list scene view
  */
void MainWindow::updateListScene()
{

    // REFRESH
    ui->listScene->clear();                                         //empty the current list
    unsigned int countScene = DHDK_getSceneCount(_show);            //get the count of scene

    for (DHDK_UINT i = 0; i < countScene; i++) {                    //display list of steps
        DHDK_UINT hScene = DHDK_getSceneFromCounter(_show, i);      //get the scene handler

        QString name;
        char strBufrSize[128];
        if (DHDK_getEnglishNameForSceneCounter(_show, i, strBufrSize, sizeof(strBufrSize))) {
            name = strBufrSize;
        }

        //PORT TRIGGER
        DHDK_UINT addressTrigger = DHDK_getAddressTrigger(hScene);  //addressTrigger is a Decimal
        if (addressTrigger != 0) {
            name += QString(" | Address %1").arg(addressTrigger);
        }

        //TIME TRIGGER

        char strBufrSize_nameTimeTrigger[128];
        DHDK_UINT countTimeTrigger = DHDK_getCountTimeTrigger(hScene);
        if (countTimeTrigger > 0) {
            for (DHDK_UINT incTimer = 0; incTimer < countTimeTrigger; incTimer++) {
                if (DHDK_getTimeTriggerDescription(DHDK_getTimeTrigger(incTimer, hScene),
                                                   strBufrSize_nameTimeTrigger, sizeof(strBufrSize_nameTimeTrigger))) {
                    name += QString(" | TimeTrigger %1").arg(strBufrSize_nameTimeTrigger);
                }
            }
        }


        //display it in the list step ui
        QListWidgetItem *temp = new QListWidgetItem(ui->listScene); //create a temporary widget
        temp->setText(name);             //add text
        temp->setData(Qt::UserRole, QVariant((uint) hScene));       //add data to pass when it's selected

        if (hScene ==
                DHDK_INVALID_HANDLE) {                              //if the handler is not correct, indicate it's not valid
            temp->setText(QString("Invalid scene %1").arg(hScene)); //add text
            temp->setFlags(temp->flags() & ~Qt::ItemIsEnabled);
        }
        ui->listScene->addItem(temp);                               //add the new widget to the list
    }
}




//--------------------------------------------------------------------------------------------------------------//
//-------------------------------------------  PRIVATE SLOTS ---------------------------------------------------//
//--------------------------------------------------------------------------------------------------------------//




/*!
  * \brief --Step1 : load DHDK
  */
void MainWindow::on_pushButton_Load_clicked()
{
    DHDK_UINT protocols = 0;
    if (ui->checkBox_DasUsb->isChecked())
        protocols |= DHDK_DASUSB;
    if (ui->checkBox_DasNet->isChecked())
        protocols |= DHDK_DASNET;

    char text[] = "Qt Demo DHDK";
    char *title = text;
    DHDK_init(protocols, title);
}



/*!
  * \brief When the "enumerate" button is pushed
  */
void MainWindow::on_pushButton_Enumerate_clicked()
{
    _hDevice = DHDK_INVALID_HANDLE;
    _hDmxUniverse = DHDK_INVALID_HANDLE;

//-- Step 2: Enumerate
    ui->listWidget_Device->clear();
    qApp->processEvents();
    ui->listWidget_Device->selectedItems().clear();
    _hDevice = DHDK_INVALID_HANDLE; //new enumeration invalidate all previous used device

    if (!DHDK_enumerate()) {
        QMessageBox::warning(this, "Error",
                             QString("An error occurred while enumerating\n Error No: %1").arg(DHDK_getLastError()));
    }

//--Build the list of devices

    for (DHDK_UINT cpt = 0; cpt < DHDK_getDeviceCount(); cpt ++) {
        DHDK_DEVICE_HANDLE hDevice = DHDK_getDevice(cpt);

        char strBufrSize[128];
        QString itemStr;

        DHDK_UINT protocol = DHDK_getDeviceProtocol(hDevice);
        switch (protocol) {                                                     //get Type of protocol usb, net...
        case DHDK_DASUSB:
            itemStr += QString("[DASUSB] ");
            break;
        case DHDK_DASNET:
            itemStr += QString("[DASNET] ");
            break;
        default:
            itemStr += QString("[UNKNOWN] ");
            break;
        }

        if (DHDK_getDeviceTypeName(hDevice, strBufrSize,
                                   sizeof(strBufrSize))) { //get type name (stick3, siudi9...)
            itemStr += QString::fromUtf8(strBufrSize);
        }

        if (DHDK_getDeviceName(hDevice, strBufrSize, sizeof(strBufrSize))) {    //get name of the device
            itemStr += " - ";
            itemStr += QString::fromUtf8(strBufrSize);
        }

        DHDK_UINT sn = DHDK_getDeviceSerial(hDevice);                           //get the serial number
        if (sn != DHDK_UINT_ERROR) {
            itemStr += QString(" [%1]").arg(sn);
        }

        QListWidgetItem *temp = new QListWidgetItem(ui->listWidget_Device);     //add to the list
        temp->setText(itemStr);
        temp->setData(Qt::UserRole, QVariant((uint) hDevice));

        ui->listWidget_Device->addItem(temp);
    }
}


/*!
  * \brief --Step 3: pick a device
  */
void MainWindow::on_listWidget_Device_currentItemChanged(QListWidgetItem *current,
        QListWidgetItem *previous)
{
    Q_UNUSED(previous);
    bool ok;
    if (current) {
        _hDevice = (DHDK_HANDLE) current->data(Qt::UserRole).toUInt(&ok);
        if (!ok) _hDevice = DHDK_INVALID_HANDLE;
    } else {
        _hDevice = DHDK_INVALID_HANDLE;
    }
}


/*!
  * \brief --Step 4: open the device
  */
void MainWindow::on_pushButton_Open_clicked()
{
    if (!DHDK_openDevice(_hDevice)) {
        QMessageBox::warning(this, "Error",
                             QString("An error occurred while opening a device\n Error No: %1").arg(DHDK_getLastError()));
    } else {

        //-- prepare Step 5
        DHDK_UINT universeCount = DHDK_getDmxUniverseCount(_hDevice);
        if (universeCount == DHDK_UINT_ERROR) {
            QMessageBox::warning(this, "Error",
                                 QString("An error occurred while getting universe count\n Error No: %1").arg(DHDK_getLastError()));
        } else if (universeCount == 0) {
            ui->spinBox_Universe->setEnabled(false);
            ui->radioButton_DmxIn->setEnabled(false);
            ui->radioButton_DmxOut->setEnabled(false);
        } else {
            ui->spinBox_Universe->setEnabled(true);
            ui->spinBox_Universe->setMaximum( universeCount - 1);
            ui->spinBox_Universe->setValue(0);
        }

        //-- prepare step 9
        DHDK_UINT btCount = DHDK_getButtonCount(_hDevice);
        if (btCount == DHDK_UINT_ERROR) {
            if (DHDK_getLastError() != XHL_Error_XHL_FunctionalityNotSupportedByDevice) {
                QMessageBox::warning(this, "Error",
                                     QString("An error occurred while getting button count\n Error No: %1").arg(DHDK_getLastError()));
            } else {
                ui->label_ButtonStatus->setText("Not Supported");
            }
            ui->comboBox_Button->setEnabled(false);
        } else if (btCount == 0) {
            ui->comboBox_Button->setEnabled(false);
        } else {
            ui->comboBox_Button->setEnabled(true);
            ui->comboBox_Button->clear();
            for (unsigned int cpt = 0; cpt < btCount; cpt ++) {
                char strBufrSize[128];
                QString itemStr;

                if (DHDK_getButtonName(_hDevice, cpt, strBufrSize, sizeof(strBufrSize))) {
                    itemStr = QString::fromUtf8(strBufrSize);
                }

                ui->comboBox_Button->addItem(itemStr, cpt);

            }
        }



    }

    //display or not the StandAlone view
    toggleStandAloneView(DHDK_isStandAloneSupported(_hDevice));

    ui->spinBox_Universe->setValue(0);
    on_spinBox_Universe_valueChanged(0);

}



/*!
  * \brief --Step5: pick a universe
  */
void MainWindow::on_spinBox_Universe_valueChanged(int arg1)
{
    _hDmxUniverse = DHDK_getDmxUniverse(_hDevice, arg1);
    if (_hDmxUniverse == DHDK_INVALID_HANDLE) {
        QMessageBox::warning(this, "Error",
                             QString("An error occurred while chosing a universe\n Error No: %1").arg(DHDK_getLastError()));
    } else {
        DHDK_UINT univFeature =  DHDK_getDmxUniverseFeatures(_hDmxUniverse);


        ui->radioButton_DmxIn->setEnabled((univFeature & DHDK_DMXIN) > 0);
        ui->radioButton_DmxOut->setEnabled((univFeature & DHDK_DMXOUT) > 0);

        ui->radioButton_DmxIn->setChecked(ui->radioButton_DmxIn->isEnabled());
        ui->radioButton_DmxOut->setChecked(ui->radioButton_DmxOut->isEnabled());


        DHDK_UINT maxChannel =  DHDK_getLiveChannelsCount(_hDmxUniverse);
        ui->label_maxLiveChannels->setText(QString("%1").arg(maxChannel));
        ui->spinBox_Channel->setMaximum(maxChannel-1);
    }
}


/*!
  * \brief -- step6:
  */
void MainWindow::on_radioButton_DmxOut_toggled(bool checked)
{
    if (checked) {
        ui->label_SendReceiveDmx->setText("Step 7: send Dmx");
        DHDK_configureDmxUniverse(_hDmxUniverse, DHDK_DMXOUT);
    }
}

void MainWindow::on_radioButton_DmxIn_toggled(bool checked)
{
    if (checked) {
        DHDK_configureDmxUniverse(_hDmxUniverse, DHDK_DMXIN);
        ui->label_SendReceiveDmx->setText("Step 7: receive Dmx");
    }

}


/*!
  * \brief -- step 7: play with DMX:
  */
void MainWindow::on_horizontalSlider_Value_valueChanged(int value)
{
    ui->label_DmxValue->setText(QString("%1").arg(value));
    if (ui->radioButton_DmxOut->isChecked()) {
        //we are sending: update DmxBuffer form UI
        unsigned int iChannel = ui->spinBox_Channel->value();
        if (iChannel <= sizeof(_dmxBuffer))
            _dmxBuffer[iChannel] = value;
    }
}

void MainWindow::on_spinBox_Channel_valueChanged(int arg1)
{
    if ((unsigned int)arg1 < DMX512_MAX_CHANNEL_COUNT) {
        ui->horizontalSlider_Value->setValue(_dmxBuffer[arg1]);
    }
}


void MainWindow::update()
{
    if (_hDmxUniverse != DHDK_INVALID_HANDLE) {

        if (ui->radioButton_DmxOut->isChecked()) {
            //we are sending
            if (!DHDK_sendDmx(_hDmxUniverse, _dmxBuffer, 512)) {
                //MANAGE ERROR
            }
        }

        if (ui->radioButton_DmxIn->isChecked()) {
            //we are receving
            if (DHDK_receiveDmx(_hDmxUniverse, _dmxBuffer)) {
                //update UI from DMX buffer
                unsigned int iChanel = ui->spinBox_Channel->value();
                if (iChanel <= sizeof(_dmxBuffer))
                    ui->horizontalSlider_Value->setValue(_dmxBuffer[iChanel]);
            }
        }
    }

//--Step 8: Play With IO

    DHDK_UINT port = DHDK_getPort(_hDevice);
    if (port != DHDK_UINT_ERROR) {
        ui->checkBox_P1->setChecked((port & (1 << 0)) > 0);
        ui->checkBox_P2->setChecked((port & (1 << 1)) > 0);
        ui->checkBox_P3->setChecked((port & (1 << 2)) > 0);
        ui->checkBox_P4->setChecked((port & (1 << 3)) > 0);
        ui->checkBox_P5->setChecked((port & (1 << 4)) > 0);
        ui->checkBox_P6->setChecked((port & (1 << 5)) > 0);
        ui->checkBox_P7->setChecked((port & (1 << 6)) > 0);
        ui->checkBox_P8->setChecked((port & (1 << 7)) > 0);
        ui->checkBox_P9->setChecked((port & (1 << 8)) > 0);
        ui->checkBox_P10->setChecked((port & (1 << 9)) > 0);
        ui->checkBox_P11->setChecked((port & (1 << 10)) > 0);
        ui->checkBox_P12->setChecked((port & (1 << 11)) > 0);
        ui->checkBox_P13->setChecked((port & (1 << 12)) > 0);
        ui->checkBox_P14->setChecked((port & (1 << 13)) > 0);
        ui->checkBox_P15->setChecked((port & (1 << 14)) > 0);
        ui->checkBox_P16->setChecked((port & (1 << 15)) > 0);
    }


//-- Step 9 play with Button

    int i = ui->comboBox_Button->currentIndex();
    if (i != -1) {
        bool ok;
        DHDK_UINT btIndex =  ui->comboBox_Button->itemData(i).toUInt(&ok);
        DHDK_UINT btState =  DHDK_getButtonState(_hDevice, btIndex);
        switch (btState) {
        case DHDK_UINT_ERROR:
            ui->label_ButtonStatus->setText(QString("Error No: %1").arg(DHDK_getLastError()));
            break;
        case 0:
            ui->label_ButtonStatus->setText(QString("Leave"));
            break;
        case 1:
            ui->label_ButtonStatus->setText(QString("Pressed"));
            break;
        default:
            //unmanaged state?
            Q_ASSERT(false);
        }
    }
}




/*!
  * \brief -- Step 10: Close device:
  */
void MainWindow::on_pushButton_Close_clicked()
{
    _timer.stop();
    DHDK_closeDevice(_hDevice);
    _hDmxUniverse = DHDK_INVALID_HANDLE;
}


/*!
  * \brief -- Step 11: unload DHDK:
  */
void MainWindow::on_pushButton_clicked()
{
    DHDK_deinit();
}





//--------------------------- STAND ALONE MODE SLOTS-------------------------//



void MainWindow::on_createShow_button_clicked()
{
    //if show existed already, erase the current one for creating a new one !
    if (_show != DHDK_INVALID_HANDLE) {
        //delete existing show !
        DHDK_deleteShow(_show);
        //clean StandAloneView
        initNewStandAloneShow();
    }

    _channelsForCreateShow = ui->horizontalSlider_channels->value();

    if (_channelsForCreateShow == 0) {
        QMessageBox::warning(this, "Error", "Can not create show with 0 channel");
    } else {
        _show = DHDK_createCsaShow(_channelsForCreateShow, _hDevice); //create Computering StandAlone Show

        arraySlidersChannel = (QSlider **)malloc(_channelsForCreateShow * sizeof(QSlider *));
        arrayCheckBoxChannel = (QCheckBox **)malloc(_channelsForCreateShow * sizeof(QCheckBox *));
        QSignalMapper *mapper = new QSignalMapper(this);
        QSignalMapper *mapper2 = new QSignalMapper(this);

        //display sliders representing channels
        for (DHDK_UINT i = 0; i < _channelsForCreateShow; i++) {
            arraySlidersChannel[i] = new QSlider();
            arrayCheckBoxChannel[i] = new QCheckBox();

            QVBoxLayout *verticalLayout = new QVBoxLayout();
            verticalLayout->addWidget(arraySlidersChannel[i]);
            verticalLayout->addWidget(arrayCheckBoxChannel[i]);
            //add widget
            //ui->slidersDisplay->addWidget(arraySlidersChannel[i]);
            ui->slidersDisplay->addLayout(verticalLayout);

            //map
            connect(arrayCheckBoxChannel[i], SIGNAL(clicked()), mapper2, SLOT(map()));
            mapper2->setMapping(arrayCheckBoxChannel[i], i);
            bool result = DHDK_hasFadeTransitionChannel(_show, i);
            arrayCheckBoxChannel[i]->setChecked(result);
            arrayCheckBoxChannel[i]->setToolTip("Enable/disable fade transition");

            connect(arraySlidersChannel[i], SIGNAL(sliderReleased()), mapper, SLOT(map()));
            mapper->setMapping(arraySlidersChannel[i], i);
            arraySlidersChannel[i]->setMaximum(255);
            arraySlidersChannel[i]->show();

        }
        connect(mapper2, SIGNAL(mapped(int)), this,
                SLOT(on_valueSliderCheckBox_clicked(int))); //connect all sliders to the SLOT
        connect(mapper, SIGNAL(mapped(int)), this,
                SLOT(on_valueSliderChannelsChange_valueChanged(int))); //connect all sliders to the SLOT
    }

}

void MainWindow::on_valueSliderCheckBox_clicked(int indexChannel)
{
    QCheckBox *checkBox = arrayCheckBoxChannel[indexChannel];//retrieve slider object
    DHDK_setFadeTransitionChannel(_show, indexChannel, checkBox->isChecked()); //set value slider
}

void MainWindow::on_valueSliderChannelsChange_valueChanged(int indexChannel)
{
    if (_stepSelected == DHDK_INVALID_HANDLE) {
        QMessageBox::information(this, "Oh!", "please pick a step first!");
    } else {
        QSlider *slider = arraySlidersChannel[indexChannel];//retrieve slider object
        DHDK_setValueChannel(indexChannel, slider->value(), _stepSelected); //set value slider
    }
}

void MainWindow::on_writeDemoShow_button_clicked()
{
    if (DHDK_writeDemoShow(_hDevice)) {
        QMessageBox::information(this, "Great", "Demo show has been successfully written !");
    } else {
        QMessageBox::warning(this, "Error", "Impossible to write demo show");
    }
}

void MainWindow::on_addScene_button_clicked()
{
    if (_show == DHDK_INVALID_HANDLE) {
        QMessageBox::warning(this, "Error", "Show not created, please create show first");
    } else {
        DHDK_UINT newScene = DHDK_createCsaScene(_show);//create a new scene and add it to the current show

        QString name;
        char strBufrSize[128];
        if (DHDK_getEnglishNameForSceneCounter(_show, DHDK_getSceneCount(_show) - 1, strBufrSize,
                                               sizeof(strBufrSize))) {
            name = strBufrSize;
        }
        DHDK_createCsaStep(_show, newScene);

        //display it in the list scene ui
        QListWidgetItem *temp = new QListWidgetItem(ui->listScene);
        temp->setText(name);//add text
        temp->setData(Qt::UserRole,      QVariant((uint) newScene));//add data to pass when it's selected

        ui->listScene->addItem(temp);
    }
}

void MainWindow::on_addStep_button_clicked()
{
    if (_sceneSelected == DHDK_INVALID_HANDLE) {
        QMessageBox::warning(this, "Error", "You must select a scene to add steps");
    } else {
        DHDK_STEP_HANDLE newStep = DHDK_createCsaStep(_show,
                                   _sceneSelected);//create a new step and add it to the current scene

        //display it in the list Step ui
        QListWidgetItem *temp = new QListWidgetItem(ui->listStep);
        temp->setText(QString("Step %1, fade : %2s, hold : %3s").arg(newStep).arg((int)DHDK_getFadeTime(
                          newStep) / MILISECOND_IN_SECOND).arg((int)DHDK_getHoldTime(newStep) /
                                  MILISECOND_IN_SECOND)); //add text
        temp->setData(Qt::UserRole,      QVariant((uint) newStep));//add data to pass when it's selected

        ui->listStep->addItem(temp);
    }
}

void MainWindow::on_listScene_currentItemChanged(QListWidgetItem *current,
        QListWidgetItem *previous)
{
    Q_UNUSED(previous);
    bool ok;
    //check if "current" is valid
    if (current) {
        _sceneSelected = (DHDK_HANDLE) current->data(Qt::UserRole).toUInt(
                             &ok); //via data attribute, retrieve the scene handler
        if (!ok) _sceneSelected = DHDK_INVALID_HANDLE;
    } else {
        _sceneSelected = DHDK_INVALID_HANDLE;
    }
    //test if the scene handler is ok
    if (_sceneSelected != DHDK_INVALID_HANDLE) {
        updateListStep();//update list of step
    }
}

void MainWindow::on_listStep_currentItemChanged(QListWidgetItem *current, QListWidgetItem *previous)
{
    Q_UNUSED(previous);
    bool ok;
    //check if "current" is valid
    if (current) {
        _stepSelected = (DHDK_HANDLE) current->data(Qt::UserRole).toUInt(
                            &ok);//via data attribute, retrieve the step handler
        if (!ok) _stepSelected = DHDK_INVALID_HANDLE;
    } else {
        _stepSelected = DHDK_INVALID_HANDLE;
    }

    if (_stepSelected != DHDK_INVALID_HANDLE) {
        //set the sliders at the right Value
        DHDK_UINT channelCount = DHDK_ChannelsCount(_stepSelected);
        for (DHDK_UINT inc = 0; inc < channelCount; inc++) {
            arraySlidersChannel[inc]->setValue(DHDK_getValueChannel(inc, _stepSelected));
        }

        // divide by MILISECOND_IN_SECOND because we have value in milisecond and we want second => float cast to int
        ui->fadeTime->setValue((int)DHDK_getFadeTime(_stepSelected) / MILISECOND_IN_SECOND);
        ui->holdTime->setValue((int)DHDK_getHoldTime(_stepSelected) / MILISECOND_IN_SECOND);
    }
}

void MainWindow::on_applyFadeHoldTime_button_clicked()
{
    if (_stepSelected == DHDK_INVALID_HANDLE) {
        QMessageBox::warning(this, "Oh", "You must select a Step");
    } else {
        int holdTime = ui->holdTime->value() * MILISECOND_IN_SECOND; //put value in ms
        int fadeTime = ui->fadeTime->value() * MILISECOND_IN_SECOND; //put value in ms

        DHDK_setHoldTime(_stepSelected, holdTime);
        DHDK_setFadeTime(_stepSelected, fadeTime);
        updateListStep();
    }
}

void MainWindow::on_writeShow_button_clicked()
{
    if (_show == DHDK_INVALID_HANDLE) {
        QMessageBox::warning(this, "Error", "No show created!");
    } else {
        if (DHDK_writeShow(_show, _hDevice)) {
            QMessageBox::information(this, "Great", "Show written successfully!");
        } else {
            QMessageBox::warning(this, "Error", "Error when write the show");
        }
    }
}

void MainWindow::on_removeScene_button_clicked()
{
    if (_sceneSelected == DHDK_INVALID_HANDLE) {
        QMessageBox::warning(this, "Oh", "You must select a Scene");
    } else {
        int count = ui->listScene->currentRow();
        if (DHDK_deleteCsaScene(_show, count)) {
            updateListScene();
            ui->listStep->clear();
        }
    }
}

void MainWindow::on_removeStep_button_clicked()
{
    if (_stepSelected == DHDK_INVALID_HANDLE) {
        QMessageBox::warning(this, "Oh", "You must select a Step");
    } else {
        int index = ui->listStep->currentRow();
        if (DHDK_deleteCsaStep(index, _sceneSelected)) {
            updateListStep();
        }
    }
}

void MainWindow::on_toolBox_currentChanged(int index)
{

    switch (index) {
    case INITIALIZATION:            //initialisation
        break;
    case PLAY_WITH_DEVICE:          //Play With Device
        _timer.start(1000 / FREQ);  //-- prepare timer for step 7, 8, 9
        break;
    case STAND_ALONE:               // Stand Alone
        _timer.stop();
        break;
    case FINALIZATION:              //Finalization
        break;
    default:
        break;
    }
}

void MainWindow::on_portTrigger_button_clicked()
{

    if (_sceneSelected != DHDK_INVALID_HANDLE) {
        //  --Window construction
        //-----------------------

        QStringList items;
        int numberPort = DHDK_getMaxPortTriggerCount(
                             _hDevice); //get the number of trigger port available on the device

        items << tr("None"); //first row as "None".
        for (int inc = 1; inc <= numberPort; inc++) { //add the trigger port
            items << tr(QString("Port %1").arg(inc).toStdString().c_str());
        }

        bool ok;
        //generate the modal
        QString item = QInputDialog::getItem(this, tr("Port trigerring"), tr("Select the port trigger :"),
                                             items, 0, false, &ok);


        //  --return of event
        //----------------------

        if (ok && !item.isEmpty()) { //if no errors
            if (item == "None") {
                DHDK_setTriggerAddressToScene(_sceneSelected, 0);
            } else {
                //get the number from string
                QStringList list = item.split(' ');
                QString choosenPort = list.last();

                DHDK_addTriggerPortToScene(_sceneSelected, choosenPort.toInt());
            }
        }
    } else {
        QMessageBox::warning(this, "Oh", "You must select a Scene!");
    }
    updateListScene();
}



void MainWindow::on_timeTrigger_button_clicked()
{
    if (_sceneSelected != DHDK_INVALID_HANDLE) {
        TimeTrigger *wdg = new TimeTrigger(_show, _sceneSelected, this);
        wdg->setAttribute(Qt::WA_DeleteOnClose);
        wdg->show();
    } else {
        QMessageBox::warning(this, "Oh", "You must select a Scene!");
    }
}
