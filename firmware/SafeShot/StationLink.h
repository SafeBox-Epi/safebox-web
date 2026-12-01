#pragma once

#include <stdint.h>

enum class InspectionPhase { Idle, Positioning, Checking, Compliant, NonCompliant, Unknown, Error, ReadError };
enum class DeviceCommand { Inspect, Status, Heartbeat };

struct PpeChecklist {
  uint8_t required = 0;
  uint8_t missing = 0;
};

inline constexpr const char *ppeLabels[] = {"Capacete", "Colete", "Óculos", "Máscara", "Luvas", "Botas"};

bool startStationLink();
bool enqueueDeviceCommand(DeviceCommand command, const char *badge = "");
void showInspectionFeedback(InspectionPhase phase, const char *detail, PpeChecklist checklist = {});
void positionForCapture(PpeChecklist checklist);
