import time
import threading
from typing import List, Dict, Optional
from dataclasses import dataclass
from enum import Enum
import numpy as np
from collections import deque

class PowerState(Enum):
    FULL_POWER = 1
    BALANCED = 2
    POWER_SAVE = 3
    IDLE = 4

class Task:
    def __init__(self, id: int, priority: int, deadline: float = 10.0, cpu_burst: float = 5.0, 
                 memory_footprint: int = 1024, is_realtime: bool = False):
        self.id = id
        self.priority = priority
        self.deadline = deadline
        self.cpu_burst = cpu_burst
        self.memory_footprint = memory_footprint
        self.is_realtime = is_realtime
        self.power_profile = 1.0
        self.start_time = 0.0
        self.status = "Queued"  # Queued, Running, Completed, Failed
    
    def to_dict(self):
        current_time = time.time()
        time_remaining = 0
        if self.start_time > 0:
            elapsed = current_time - self.start_time
            time_remaining = max(0, self.deadline - elapsed)
        
        return {
            'id': self.id,
            'priority': self.priority,
            'cpu_burst': self.cpu_burst,
            'memory_footprint': self.memory_footprint,
            'deadline': self.deadline,
            'status': self.status,
            'time_remaining': time_remaining,
            'progress': min(100, (elapsed / self.cpu_burst * 1000) * 100) if self.start_time > 0 else 0
        }

class Core:
    def __init__(self, core_id: int, max_freq: float):
        self.core_id = core_id
        self.current_task: Optional[Task] = None
        self.current_freq = max_freq
        self.max_freq = max_freq
        self.power_state = PowerState.IDLE
        self.utilization_history = deque(maxlen=100)
        self.task_start_time = 0.0

    def set_frequency(self, freq: float) -> None:
        self.current_freq = min(freq, self.max_freq)

    def update_utilization(self, utilization: float) -> None:
        self.utilization_history.append(utilization)

    def start_task(self, task: Task) -> None:
        self.current_task = task
        self.task_start_time = time.time()
        task.start_time = self.task_start_time
        self.power_state = PowerState.FULL_POWER

    def to_dict(self):
        return {
            'core_id': self.core_id,
            'current_freq': self.current_freq,
            'max_freq': self.max_freq,
            'power_state': self.power_state.name,
            'utilization': sum(self.utilization_history) / len(self.utilization_history) if self.utilization_history else 0,
            'current_task': self.current_task.to_dict() if self.current_task else None
        }

class EnergyEfficientScheduler:
    def __init__(self, num_cores: int = 4):
        self.cores = [Core(i, max_freq=2.5) for i in range(num_cores)]
        self.task_queue: List[Task] = []
        self.completed_tasks: List[Task] = []
        self.failed_tasks: List[Task] = []
        self.running = False
        self.lock = threading.Lock()
        self.task_counter = 0
        
        # Performance metrics
        self.energy_consumption = 0.0
        self.context_switches = 0
        self.missed_deadlines = 0
        self.total_cpu_time = 0.0
        self.start_time = None
        
        # Scheduler thread
        self.scheduler_thread = None

    def add_task(self, priority: int, cpu_burst: float, memory_footprint: int, deadline: float = None) -> Task:
        with self.lock:
            self.task_counter += 1
            if deadline is None:
                deadline = cpu_burst * 2
            
            task = Task(
                id=self.task_counter,
                priority=priority,
                cpu_burst=cpu_burst,
                memory_footprint=memory_footprint,
                deadline=deadline,
                is_realtime=priority >= 8
            )
            self.task_queue.append(task)
            self._sort_task_queue()
            return task

    def _sort_task_queue(self) -> None:
        # Sort by priority (highest first) and deadline (earliest first)
        self.task_queue.sort(key=lambda x: (-x.priority, x.deadline))

    def start(self) -> None:
        with self.lock:
            if not self.running:
                self.running = True
                self.start_time = time.time()
                self.scheduler_thread = threading.Thread(target=self._scheduler_loop, daemon=True)
                self.scheduler_thread.start()

    def stop(self) -> None:
        with self.lock:
            self.running = False
            if self.scheduler_thread:
                self.scheduler_thread.join(timeout=1.0)

    def _scheduler_loop(self) -> None:
        while self.running:
            with self.lock:
                self._check_deadlines()
                self._assign_tasks_to_cores()
            time.sleep(0.1)

    def _check_deadlines(self) -> None:
        current_time = time.time()
        # Check running tasks
        for core in self.cores:
            if core.current_task and core.task_start_time > 0:
                if current_time - core.task_start_time > core.current_task.deadline:
                    self.missed_deadlines += 1
                    
        # Check queued tasks
        for task in self.task_queue[:]:
            if task.start_time > 0 and current_time - task.start_time > task.deadline:
                self.missed_deadlines += 1
                self.task_queue.remove(task)

    def _assign_tasks_to_cores(self) -> None:
        # Find idle cores
        idle_cores = [core for core in self.cores if core.current_task is None]
        
        # Assign tasks to idle cores
        while idle_cores and self.task_queue:
            core = idle_cores.pop(0)
            task = self.task_queue.pop(0)
            
            # Start task execution
            core.start_task(task)
            threading.Thread(target=self._execute_task, args=(core, task), daemon=True).start()

    def _execute_task(self, core: Core, task: Task) -> None:
        try:
            task.status = "Running"
            task.start_time = time.time()
            core.start_task(task)
            
            # Simulate task execution
            time.sleep(task.cpu_burst / 1000)  # Convert ms to seconds
            
            with self.lock:
                execution_time = time.time() - task.start_time
                self.total_cpu_time += execution_time
                
                # Update metrics
                if execution_time > task.deadline:
                    self.missed_deadlines += 1
                    task.status = "Failed"
                    self.failed_tasks.append(task)
                else:
                    task.status = "Completed"
                    self.completed_tasks.append(task)
                
                # Update energy consumption
                self.energy_consumption += execution_time * core.current_freq * task.power_profile
                
                # Reset core state
                core.current_task = None
                core.power_state = PowerState.IDLE
                core.task_start_time = 0
                
        except Exception as e:
            print(f"Error executing task {task.id}: {e}")
            task.status = "Failed"
            self.failed_tasks.append(task)

    def get_metrics(self) -> Dict:
        with self.lock:
            current_time = time.time()
            uptime = (current_time - self.start_time) if self.start_time else 0
            
            return {
                'status': 'Running' if self.running else 'Stopped',
                'cores': [core.to_dict() for core in self.cores],
                'queued_tasks': len(self.task_queue),
                'completed_tasks': len(self.completed_tasks),
                'failed_tasks': len(self.failed_tasks),
                'energy_consumption': round(self.energy_consumption, 2),
                'context_switches': self.context_switches,
                'missed_deadlines': self.missed_deadlines,
                'cpu_utilization': round((self.total_cpu_time / (uptime * len(self.cores))) * 100, 1) if uptime > 0 else 0,
                'uptime': round(uptime, 1)
            }

    def get_active_tasks(self) -> List[Dict]:
        with self.lock:
            active_tasks = []
            
            # Include tasks currently running on cores
            for core in self.cores:
                if core.current_task:
                    active_tasks.append(core.current_task.to_dict())
            
            # Include tasks in queue
            for task in self.task_queue:
                active_tasks.append(task.to_dict())
            
            return active_tasks
