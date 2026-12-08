#ifndef TIMETRIGGER_H
#define TIMETRIGGER_H

#include <QDialog>
#include <LsHardDevKit.h>
#include "mainwindow.h"

namespace Ui {
class TimeTrigger;
}

class TimeTrigger : public QDialog
{
    Q_OBJECT

public:
    explicit TimeTrigger(DHDK_SHOW_HANDLE hShow, DHDK_SCENE_HANDLE sceneSelected,QWidget *parent = 0);
    ~TimeTrigger();

private slots:
    void on_buttonBox_accepted();

    void on_radioButton_between2Days2HoursRepeat_clicked();

    void on_radioButton_eachDays2HoursRepeat_clicked();

    void on_radioButton_specificDay2BetweenHoursRepeat_clicked();

    void on_radioButton_eachDaysSpecificHour_clicked();

    void on_radioButton_between2DaysSpecificHour_clicked();

    void on_radioButton_specificDaysSpecificHour_clicked();

private:
    DHDK_SCENE_HANDLE _selectedScene = -1;
    DHDK_SHOW_HANDLE _show = -1;
    Ui::TimeTrigger *ui;
    MainWindow* _parent;

    typedef enum
    {
        BETWEEN_2DAYS_2HOURS_REPEAT,
        EACH_DAYS_2HOURS_REPEAT,
        SPECIFY_DAY_2BETWEEN_HOURS,
        EACH_DAYS_SPECIFY_HOUR,
        BETWEEN_2_DAYS_SPECIFY_HOUR,
        SPECIFY_DAYS_SPECIFY_HOUR,
    }timeTriggerType;

    timeTriggerType timeTriggerChoosen = BETWEEN_2DAYS_2HOURS_REPEAT;
    DHDK_TIME_TRIGGER_HANDLE _timeTriggerHandler = DHDK_INVALID_HANDLE;

};

#endif // TIMETRIGGER_H
