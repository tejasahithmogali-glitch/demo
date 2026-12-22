// Find the elements from index.html that the dashboard needs.
const taskForm = document.getElementById("task-form");
const taskInput = document.getElementById("task-input");
const taskDueDateInput = document.getElementById("task-due-date");
const taskPriorityInput = document.getElementById("task-priority");
const taskSubjectInput = document.getElementById("task-subject");
const taskList = document.getElementById("task-list");
const overviewTaskList = document.getElementById("overview-task-list");
const assignmentSearch = document.getElementById("assignment-search");
const totalTasksDisplay = document.getElementById("total-tasks");
const completedTasksDisplay = document.getElementById("completed-tasks");
const remainingTasksDisplay = document.getElementById("remaining-tasks");
const attendanceForm = document.getElementById("attendance-form");
const attendanceDateInput = document.getElementById("attendance-date");
const attendanceStatusInput = document.getElementById("attendance-status");
const attendanceList = document.getElementById("attendance-list");
const attendanceDaysDisplay = document.getElementById("attendance-days");
const attendancePresentDisplay = document.getElementById("attendance-present");
const attendanceRateDisplay = document.getElementById("attendance-rate");
const navigationButtons = document.querySelectorAll(".nav-button");
const viewPanels = document.querySelectorAll("[data-view-panel]");
const sidebar = document.getElementById("sidebar");
const mobileMenuButton = document.getElementById("mobile-menu-button");
const dashboardHeader = document.querySelector(".dashboard-header");

if (
  !taskForm ||
  !taskInput ||
  !taskDueDateInput ||
  !taskPriorityInput ||
  !taskSubjectInput ||
  !taskList ||
  !overviewTaskList ||
  !assignmentSearch ||
  !totalTasksDisplay ||
  !completedTasksDisplay ||
  !remainingTasksDisplay ||
  !attendanceForm ||
  !attendanceDateInput ||
  !attendanceStatusInput ||
  !attendanceList ||
  !attendanceDaysDisplay ||
  !attendancePresentDisplay ||
  !attendanceRateDisplay ||
  !sidebar ||
  !mobileMenuButton ||
  !dashboardHeader ||
  navigationButtons.length === 0 ||
  viewPanels.length === 0
) {
  throw new Error("The dashboard is missing one or more required HTML elements.");
}

const taskStorageKey = "student-dashboard-tasks";
const attendanceStorageKey = "student-dashboard-attendance";
const validPriorities = ["low", "medium", "high"];
let tasks = [];
let attendanceRecords = [];

// Add one accessible message area for form and storage feedback.
const statusMessage = document.createElement("p");
statusMessage.id = "dashboard-status";
statusMessage.setAttribute("role", "status");
statusMessage.setAttribute("aria-live", "polite");
dashboardHeader.insertAdjacentElement("afterend", statusMessage);

function showMessage(message) {
  statusMessage.textContent = message;
}

// Show the selected panel and keep the sidebar state in sync.
function activateView(viewName) {
  const selectedPanel = document.querySelector(
    `[data-view-panel="${viewName}"]`
  );
  if (!selectedPanel) {
    return;
  }

  viewPanels.forEach((panel) => {
    panel.hidden = panel !== selectedPanel;
  });
  navigationButtons.forEach((button) => {
    const isActive = button.dataset.view === viewName;
    button.classList.toggle("active", isActive);
    if (isActive) {
      button.setAttribute("aria-current", "page");
    } else {
      button.removeAttribute("aria-current");
    }
  });
  sidebar.classList.remove("is-open");
  mobileMenuButton.setAttribute("aria-expanded", "false");
}

navigationButtons.forEach((button) => {
  button.addEventListener("click", () => activateView(button.dataset.view));
});

document.querySelectorAll("[data-go-to]").forEach((button) => {
  button.addEventListener("click", () => activateView(button.dataset.goTo));
});

document.querySelector(".brand")?.addEventListener("click", (event) => {
  event.preventDefault();
  activateView("overview");
});

mobileMenuButton.addEventListener("click", () => {
  const isOpen = sidebar.classList.toggle("is-open");
  mobileMenuButton.setAttribute("aria-expanded", String(isOpen));
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && sidebar.classList.contains("is-open")) {
    sidebar.classList.remove("is-open");
    mobileMenuButton.setAttribute("aria-expanded", "false");
    mobileMenuButton.focus();
  }
});

// Format today's date using local time so the date input is correct worldwide.
function getTodayDate() {
  const today = new Date();
  const year = today.getFullYear();
  const month = String(today.getMonth() + 1).padStart(2, "0");
  const day = String(today.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function isValidDate(value) {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) {
    return false;
  }

  const [year, month, day] = value.split("-").map(Number);
  const parsedDate = new Date(year, month - 1, day);
  return (
    parsedDate.getFullYear() === year &&
    parsedDate.getMonth() === month - 1 &&
    parsedDate.getDate() === day
  );
}

// Load existing tasks and supply defaults for tasks saved by the earlier version.
function loadTasks() {
  let savedTasks;

  try {
    const savedData = localStorage.getItem(taskStorageKey);
    if (savedData === null) {
      return [];
    }

    savedTasks = JSON.parse(savedData);
  } catch (error) {
    console.error("Could not load saved tasks from localStorage.", error);
    showMessage("Saved tasks could not be loaded. You can still add tasks for this visit.");
    return [];
  }

  const hasValidTasks =
    Array.isArray(savedTasks) &&
    savedTasks.every(
      (task) =>
        task &&
        typeof task.id === "string" &&
        typeof task.title === "string" &&
        typeof task.completed === "boolean"
    );

  if (!hasValidTasks) {
    console.error("Saved task data has an unexpected format.");
    showMessage("Saved task data could not be read. You can add new tasks.");
    return [];
  }

  return savedTasks.map((task) => ({
    ...task,
    dueDate: isValidDate(task.dueDate) ? task.dueDate : "",
    priority: validPriorities.includes(task.priority) ? task.priority : "medium",
    subject: typeof task.subject === "string" && task.subject.trim()
      ? task.subject.trim()
      : "General",
  }));
}

// Load attendance dates saved in the browser.
function loadAttendance() {
  let savedRecords;

  try {
    const savedData = localStorage.getItem(attendanceStorageKey);
    if (savedData === null) {
      return [];
    }

    savedRecords = JSON.parse(savedData);
  } catch (error) {
    console.error("Could not load attendance from localStorage.", error);
    showMessage("Saved attendance could not be loaded. You can still record attendance.");
    return [];
  }

  const hasValidRecords =
    Array.isArray(savedRecords) &&
    savedRecords.every(
      (record) =>
        record &&
        isValidDate(record.date) &&
        (record.status === "present" || record.status === "absent")
    );

  if (!hasValidRecords) {
    console.error("Saved attendance data has an unexpected format.");
    showMessage("Saved attendance data could not be read. You can record new attendance.");
    return [];
  }

  return Array.from(
    new Map(savedRecords.map((record) => [record.date, record])).values()
  );
}

// Save tasks and attendance independently so one storage issue does not block the other.
function saveTasks() {
  try {
    localStorage.setItem(taskStorageKey, JSON.stringify(tasks));
    showMessage("");
  } catch (error) {
    console.error("Could not save tasks to localStorage.", error);
    showMessage("Tasks are available for this visit, but could not be saved.");
  }
}

function saveAttendance() {
  try {
    localStorage.setItem(attendanceStorageKey, JSON.stringify(attendanceRecords));
    showMessage("");
  } catch (error) {
    console.error("Could not save attendance to localStorage.", error);
    showMessage("Attendance is available for this visit, but could not be saved.");
  }
}

// Build one assignment card so the same interactive UI can appear in both views.
function createTaskCard(task) {
  const today = getTodayDate();
  const listItem = document.createElement("li");
  listItem.className = "task-item";
  if (task.completed) {
    listItem.classList.add("completed");
  }
  if (task.dueDate && task.dueDate < today && !task.completed) {
    listItem.classList.add("overdue");
  }

  const mainRow = document.createElement("div");
  mainRow.className = "task-card-main";

  const label = document.createElement("label");
  const checkbox = document.createElement("input");
  checkbox.type = "checkbox";
  checkbox.checked = task.completed;
  checkbox.setAttribute("aria-label", `Mark "${task.title}" as completed`);
  checkbox.addEventListener("change", () => {
    tasks = tasks.map((savedTask) =>
      savedTask.id === task.id
        ? { ...savedTask, completed: checkbox.checked }
        : savedTask
    );
    saveTasks();
    renderTasks();
  });

  const title = document.createElement("span");
  title.textContent = task.title;
  if (task.completed) {
    title.style.textDecoration = "line-through";
  }
  label.append(checkbox, title);

  const deleteButton = document.createElement("button");
  deleteButton.type = "button";
  deleteButton.className = "task-delete-button";
  deleteButton.textContent = "Delete";
  deleteButton.setAttribute("aria-label", `Delete "${task.title}"`);
  deleteButton.addEventListener("click", () => {
    tasks = tasks.filter((savedTask) => savedTask.id !== task.id);
    saveTasks();
    renderTasks();
  });

  mainRow.append(label, deleteButton);
  listItem.appendChild(mainRow);

  const details = document.createElement("div");
  details.className = "task-card-details";

  const subject = document.createElement("span");
  subject.className = "task-subject";
  subject.textContent = task.subject;
  details.appendChild(subject);

  if (task.dueDate) {
    const dueDate = document.createElement("span");
    dueDate.textContent = `Due ${new Date(`${task.dueDate}T00:00:00`).toLocaleDateString()}`;
    if (task.dueDate < today && !task.completed) {
      dueDate.textContent += " · Overdue";
    }
    details.appendChild(dueDate);
  }

  const priority = document.createElement("span");
  priority.className = `task-priority priority-${task.priority}`;
  priority.textContent = `${task.priority} priority`;
  details.appendChild(priority);
  listItem.appendChild(details);
  return listItem;
}

function renderTaskList(listElement, visibleTasks, emptyMessage) {
  listElement.replaceChildren();
  if (visibleTasks.length === 0) {
    const emptyItem = document.createElement("li");
    emptyItem.className = "empty-state";
    emptyItem.textContent = emptyMessage;
    listElement.appendChild(emptyItem);
    return;
  }

  visibleTasks.forEach((task) => {
    listElement.appendChild(createTaskCard(task));
  });
}

// Calculate subject totals directly from assignments, so completion stays in sync.
function renderSubjectStatistics() {
  const subjectStatistics = document.getElementById("subject-statistics");
  if (!subjectStatistics) {
    throw new Error("The subject statistics section is missing.");
  }

  subjectStatistics.replaceChildren();
  if (tasks.length === 0) {
    const emptyMessage = document.createElement("p");
    emptyMessage.className = "empty-state";
    emptyMessage.textContent = "Add assignments to see progress by subject.";
    subjectStatistics.appendChild(emptyMessage);
    return;
  }

  const subjects = new Map();
  tasks.forEach((task) => {
    const stats = subjects.get(task.subject) || { total: 0, completed: 0 };
    stats.total += 1;
    if (task.completed) {
      stats.completed += 1;
    }
    subjects.set(task.subject, stats);
  });

  Array.from(subjects.entries())
    .sort(([firstSubject], [secondSubject]) =>
      firstSubject.localeCompare(secondSubject)
    )
    .forEach(([subject, stats]) => {
      const percentage = Math.round((stats.completed / stats.total) * 100);
      const card = document.createElement("article");
      card.className = "subject-card";

      const heading = document.createElement("h3");
      heading.textContent = subject;
      const totals = document.createElement("p");
      totals.textContent = `${stats.completed} of ${stats.total} assignments completed`;

      const progress = document.createElement("div");
      progress.className = "progress-track";
      progress.setAttribute("role", "progressbar");
      progress.setAttribute("aria-label", `${subject} completion`);
      progress.setAttribute("aria-valuemin", "0");
      progress.setAttribute("aria-valuemax", "100");
      progress.setAttribute("aria-valuenow", String(percentage));

      const progressValue = document.createElement("span");
      progressValue.className = "progress-value";
      progressValue.style.width = `${percentage}%`;
      progress.appendChild(progressValue);

      const percentageLabel = document.createElement("span");
      percentageLabel.className = "subject-percentage";
      percentageLabel.textContent = `${percentage}% complete`;
      card.append(heading, totals, progress, percentageLabel);
      subjectStatistics.appendChild(card);
    });
}

// Render assignment lists and update every count after each change.
function renderTasks() {
  const completedCount = tasks.filter((task) => task.completed).length;
  const searchTerm = assignmentSearch.value.trim().toLocaleLowerCase();
  const matchingTasks = tasks.filter((task) =>
    `${task.title} ${task.subject}`.toLocaleLowerCase().includes(searchTerm)
  );
  const upcomingTasks = [...tasks]
    .sort((first, second) => {
      if (first.completed !== second.completed) {
        return Number(first.completed) - Number(second.completed);
      }
      if (!first.dueDate) {
        return 1;
      }
      if (!second.dueDate) {
        return -1;
      }
      return first.dueDate.localeCompare(second.dueDate);
    })
    .slice(0, 5);

  renderTaskList(
    taskList,
    matchingTasks,
    searchTerm ? "No assignments match your search." : "No assignments yet. Add one to get started!"
  );
  renderTaskList(
    overviewTaskList,
    upcomingTasks,
    "No assignments yet. Add one to get started!"
  );

  totalTasksDisplay.textContent = String(tasks.length);
  completedTasksDisplay.textContent = String(completedCount);
  remainingTasksDisplay.textContent = String(tasks.length - completedCount);
  renderSubjectStatistics();
}

assignmentSearch.addEventListener("input", renderTasks);

// Show the attendance log and calculate the present-day percentage.
function renderAttendance() {
  const sortedRecords = [...attendanceRecords].sort((first, second) =>
    second.date.localeCompare(first.date)
  );
  const presentCount = attendanceRecords.filter(
    (record) => record.status === "present"
  ).length;
  const attendanceRate =
    attendanceRecords.length === 0
      ? 0
      : Math.round((presentCount / attendanceRecords.length) * 100);

  attendanceDaysDisplay.textContent = String(attendanceRecords.length);
  attendancePresentDisplay.textContent = String(presentCount);
  attendanceRateDisplay.textContent = `${attendanceRate}%`;
  attendanceList.replaceChildren();

  if (sortedRecords.length === 0) {
    const emptyMessage = document.createElement("li");
    emptyMessage.className = "empty-state";
    emptyMessage.textContent = "No attendance recorded yet.";
    attendanceList.appendChild(emptyMessage);
    return;
  }

  sortedRecords.forEach((record) => {
    const listItem = document.createElement("li");
    const recordDetails = document.createElement("div");
    recordDetails.className = "attendance-record";

    const date = document.createElement("time");
    date.dateTime = record.date;
    date.textContent = new Date(`${record.date}T00:00:00`).toLocaleDateString();

    const status = document.createElement("span");
    status.className = `attendance-status ${record.status}`;
    status.textContent = record.status === "present" ? "Present" : "Absent";
    recordDetails.append(date, status);

    const actions = document.createElement("div");
    actions.className = "attendance-actions";

    const editButton = document.createElement("button");
    editButton.type = "button";
    editButton.className = "attendance-action-button";
    editButton.textContent = "Edit";
    editButton.setAttribute("aria-label", `Edit attendance for ${record.date}`);
    editButton.addEventListener("click", () => {
      attendanceDateInput.value = record.date;
      attendanceStatusInput.value = record.status;
      attendanceDateInput.focus();
    });

    const deleteButton = document.createElement("button");
    deleteButton.type = "button";
    deleteButton.className = "attendance-action-button";
    deleteButton.textContent = "Delete";
    deleteButton.setAttribute("aria-label", `Delete attendance for ${record.date}`);
    deleteButton.addEventListener("click", () => {
      attendanceRecords = attendanceRecords.filter(
        (savedRecord) => savedRecord.date !== record.date
      );
      saveAttendance();
      renderAttendance();
    });

    actions.append(editButton, deleteButton);
    listItem.append(recordDetails, actions);
    attendanceList.appendChild(listItem);
  });
}

// Reject blank task names and save valid tasks with their date and priority.
taskForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const title = taskInput.value.trim();

  if (!title) {
    showMessage("Please enter a task before adding it.");
    taskInput.focus();
    return;
  }

  tasks.push({
    id: `${Date.now()}-${Math.random().toString(36).slice(2)}`,
    title,
    completed: false,
    subject: taskSubjectInput.value,
    dueDate: taskDueDateInput.value,
    priority: taskPriorityInput.value,
  });

  saveTasks();
  assignmentSearch.value = "";
  renderTasks();
  taskForm.reset();
  taskInput.focus();
});

// Save one attendance status per date; saving the same date updates its record.
attendanceDateInput.max = getTodayDate();
attendanceDateInput.value = getTodayDate();
attendanceForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const date = attendanceDateInput.value;

  if (!isValidDate(date)) {
    showMessage("Choose a valid date for attendance.");
    attendanceDateInput.focus();
    return;
  }

  if (date > getTodayDate()) {
    showMessage("Attendance can only be recorded for today or an earlier date.");
    attendanceDateInput.focus();
    return;
  }

  const record = { date, status: attendanceStatusInput.value };
  const existingIndex = attendanceRecords.findIndex(
    (savedRecord) => savedRecord.date === date
  );

  if (existingIndex === -1) {
    attendanceRecords.push(record);
  } else {
    attendanceRecords[existingIndex] = record;
  }

  saveAttendance();
  renderAttendance();
  attendanceDateInput.value = getTodayDate();
  attendanceStatusInput.value = "present";
});

// Restore saved information and render the dashboard when the page loads.
tasks = loadTasks();
attendanceRecords = loadAttendance();
renderTasks();
renderAttendance();
