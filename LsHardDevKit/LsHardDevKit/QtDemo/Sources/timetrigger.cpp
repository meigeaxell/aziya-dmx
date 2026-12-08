#include "timetrigger.h"
#include "ui_timetrigger.h"
#include <QMessageBox>

TimeTrigger::TimeTrigger(DHDK_SHOW_HANDLE hShow, DHDK_SCENE_HANDLE sceneSelected, QWidget *parent) :
    QDialog(parent),
    ui(new Ui::TimeTrigger)

{
    _parent = (MainWindow*)parent;
    _selectedScene = sceneSelected;
    _show = hShow;
    ui->setupUi(this);
    ui->aDay->setDisplayFormat("d/MMMM");
    ui->fromDate->setDisplayFormat("d/MMMM");
    ui->toDate->setDisplayFormat("d/MMMM");
}

TimeTrigger::~TimeTrigger()
{
    delete ui;
}

void TimeTrigger::on_buttonBox_accepted()
{
    //getInformations
    switch (timeTriggerChoosen) {
    case BETWEEN_2DAYS_2HOURS_REPEAT:

        _timeTriggerHandler = DHDK_createTimeTriggerPeriodDayPeriodHour(
                                  ui->fromDate->date().month(),
                                  ui->fromDate->date().day(),
                                  ui->fromHour->time().hour(),
                                  ui->fromHour->time().minute(),
                                  ui->toDate->date().month(),
                                  ui->toDate->date().day(),
                                  ui->toHour->time().hour(),
                                  ui->toHour->time().minute(),
                                  ui->each->time().hour(),
                                  ui->each->time().minute());
        break;
    case EACH_DAYS_2HOURS_REPEAT:
        _timeTriggerHandler = DHDK_createTimeTriggerEveryDayPeriodHour(
                                  ui->fromHour->time().hour(),
                                  ui->fromHour->time().minute(),
                                  ui->toHour->time().hour(),
                                  ui->toHour->time().minute(),
                                  ui->each->time().hour(),
                                  ui->each->time().minute());
        break;
    case SPECIFY_DAY_2BETWEEN_HOURS:
        _timeTriggerHandler = DHDK_createTimeTriggerSpecificDayPeriodHour(
                                  ui->aDay->date().month(),
                                  ui->aDay->date().day(),
                                  ui->fromHour->time().hour(),
                                  ui->fromHour->time().minute(),
                                  ui->toHour->time().hour(),
                                  ui->toHour->time().minute(),
                                  ui->each->time().hour(),
                                  ui->each->time().minute());
        break;
    case EACH_DAYS_SPECIFY_HOUR:
        _timeTriggerHandler = DHDK_createTimeTriggerEveryDayEveryHour(
                                  ui->at->time().hour(),
                                  ui->at->time().minute());
        break;
    case BETWEEN_2_DAYS_SPECIFY_HOUR:
        _timeTriggerHandler = DHDK_createTimeTriggerPeriodDaySpecificHour(
                                  ui->fromDate->date().month(),
                                  ui->fromDate->date().day(),
                                  ui->toDate->date().month(),
                                  ui->toDate->date().day(),
                                  ui->at->time().hour(),
                                  ui->at->time().minute());
        break;
    case SPECIFY_DAYS_SPECIFY_HOUR:
        _timeTriggerHandler = DHDK_createTimeTriggerSpecificDaySpecificHour(
                                  ui->aDay->date().month(),
                                  ui->aDay->date().day(),
                                  ui->at->time().hour(),
                                  ui->at->time().minute());
        break;
    default:
        _timeTriggerHandler = DHDK_INVALID_HANDLE;
        break;
    }

    if(_timeTriggerHandler != DHDK_INVALID_HANDLE) {
        DHDK_addTimeTrigger(_show, _selectedScene,_timeTriggerHandler);
        _parent->updateListScene();
    } else {
        QMessageBox::warning(this, "Oh", "Wrong parameters !!");

    }
}



void TimeTrigger::on_radioButton_between2Days2HoursRepeat_clicked()
{
    ui->aDay->setEnabled(false);
    ui->fromDate->setEnabled(true);
    ui->toDate->setEnabled(true);
    ui->fromHour->setEnabled(true);
    ui->toHour->setEnabled(true);
    ui->each->setEnabled(true);
    ui->at->setEnabled(false);

    timeTriggerChoosen = BETWEEN_2DAYS_2HOURS_REPEAT;
}

void TimeTrigger::on_radioButton_eachDays2HoursRepeat_clicked()
{
    ui->aDay->setEnabled(false);
    ui->fromDate->setEnabled(false);
    ui->toDate->setEnabled(false);
    ui->fromHour->setEnabled(true);
    ui->toHour->setEnabled(true);
    ui->each->setEnabled(true);
    ui->at->setEnabled(false);

    timeTriggerChoosen = EACH_DAYS_2HOURS_REPEAT;
}

void TimeTrigger::on_radioButton_specificDay2BetweenHoursRepeat_clicked()
{
    ui->aDay->setEnabled(true);
    ui->fromDate->setEnabled(false);
    ui->toDate->setEnabled(false);
    ui->fromHour->setEnabled(true);
    ui->toHour->setEnabled(true);
    ui->each->setEnabled(true);
    ui->at->setEnabled(false);

    timeTriggerChoosen = SPECIFY_DAY_2BETWEEN_HOURS;
}

void TimeTrigger::on_radioButton_eachDaysSpecificHour_clicked()
{
    ui->aDay->setEnabled(false);
    ui->fromDate->setEnabled(false);
    ui->toDate->setEnabled(false);
    ui->fromHour->setEnabled(false);
    ui->toHour->setEnabled(false);
    ui->each->setEnabled(false);
    ui->at->setEnabled(true);

    timeTriggerChoosen = EACH_DAYS_SPECIFY_HOUR;
}

void TimeTrigger::on_radioButton_between2DaysSpecificHour_clicked()
{
    ui->aDay->setEnabled(false);
    ui->fromDate->setEnabled(true);
    ui->toDate->setEnabled(true);
    ui->fromHour->setEnabled(false);
    ui->toHour->setEnabled(false);
    ui->each->setEnabled(false);
    ui->at->setEnabled(true);

    timeTriggerChoosen = BETWEEN_2_DAYS_SPECIFY_HOUR;
}

void TimeTrigger::on_radioButton_specificDaysSpecificHour_clicked()
{
    ui->aDay->setEnabled(true);
    ui->fromDate->setEnabled(false);
    ui->toDate->setEnabled(false);
    ui->fromHour->setEnabled(false);
    ui->toHour->setEnabled(false);
    ui->each->setEnabled(false);
    ui->at->setEnabled(true);

    timeTriggerChoosen = SPECIFY_DAYS_SPECIFY_HOUR;
}
