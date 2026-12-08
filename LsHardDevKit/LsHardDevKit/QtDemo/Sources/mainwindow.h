#ifndef MAINWINDOW_H
#define MAINWINDOW_H

#include <LsHardDevKit.h>
#include <QMainWindow>
#include <QTimer>
#include <vector>
#include <QSlider>
#include <QCheckBox>

using namespace std;

namespace Ui {
class MainWindow;
}
class QListWidgetItem;
class MainWindow : public QMainWindow
{
    Q_OBJECT
protected:
    //refresh rate of DMX + IoPort in Hz
    static const unsigned int FREQ = 40;
    static const unsigned int DMX512_MAX_CHANNEL_COUNT = 512;
    unsigned char _dmxBuffer[DMX512_MAX_CHANNEL_COUNT];

public:
    explicit MainWindow(QWidget *parent = 0);
    void updateListScene();
    ~MainWindow();

private slots:
    void update();

    void on_pushButton_Load_clicked();
    void on_pushButton_Enumerate_clicked();
    void on_pushButton_Open_clicked();
    void on_spinBox_Universe_valueChanged(int arg1);
    void on_listWidget_Device_currentItemChanged(QListWidgetItem *current, QListWidgetItem *previous);
    void on_radioButton_DmxOut_toggled(bool checked);
    void on_radioButton_DmxIn_toggled(bool checked);
    void on_pushButton_Close_clicked();
    void on_pushButton_clicked();
    void on_horizontalSlider_Value_valueChanged(int value);
    void on_spinBox_Channel_valueChanged(int arg1);
    void on_createShow_button_clicked();
    void on_writeDemoShow_button_clicked();
    void on_addScene_button_clicked();
    void on_addStep_button_clicked();
    void on_listScene_currentItemChanged(QListWidgetItem *current, QListWidgetItem *previous);
    void on_valueSliderChannelsChange_valueChanged(int indexChannel);
    void on_valueSliderCheckBox_clicked(int indexChannel);
    void on_listStep_currentItemChanged(QListWidgetItem *current, QListWidgetItem *previous);
    void on_applyFadeHoldTime_button_clicked();
    void on_writeShow_button_clicked();
    void on_removeScene_button_clicked();
    void on_removeStep_button_clicked();
    void on_toolBox_currentChanged(int index);
    void on_portTrigger_button_clicked();
    void on_timeTrigger_button_clicked();

private:
    void toggleStandAloneView(bool showView);
    void initNewStandAloneShow();
    void updateListStep();

    typedef enum
    {
        INITIALIZATION=0,
        PLAY_WITH_DEVICE=1,
        STAND_ALONE=2,
        FINALIZATION=3,
    }page;

    QSlider** arraySlidersChannel = NULL;
    QCheckBox** arrayCheckBoxChannel = NULL;
    const int MILISECOND_IN_SECOND = 1000;

    Ui::MainWindow *ui;

    QTimer _timer;

    DHDK_DEVICE_HANDLE _hDevice = DHDK_INVALID_HANDLE;
    DHDK_DMX_UNIVERSE_HANDLE _hDmxUniverse = DHDK_INVALID_HANDLE;
    DHDK_SHOW_HANDLE _show = DHDK_INVALID_HANDLE;
    DHDK_SCENE_HANDLE _sceneSelected = DHDK_INVALID_HANDLE;
    DHDK_STEP_HANDLE _stepSelected = DHDK_INVALID_HANDLE;
    DHDK_UINT _channelsForCreateShow = 0;



};

#endif // MAINWINDOW_H
