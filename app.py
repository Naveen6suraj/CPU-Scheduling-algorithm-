from flask import Flask, render_template, jsonify, request
from scheduler import EnergyEfficientScheduler
import psutil

app = Flask(__name__)
scheduler = EnergyEfficientScheduler()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/stats')
def get_stats():
    metrics = scheduler.get_metrics()
    return jsonify({
        'cpu_usage': psutil.cpu_percent(percpu=True),
        'memory_usage': psutil.virtual_memory().percent,
        'scheduler_status': metrics['status'],
        'active_tasks': scheduler.get_active_tasks(),
        'cores': metrics['cores'],
        'completed_tasks': metrics['completed_tasks'],
        'energy_consumption': metrics['energy_consumption'],
        'context_switches': metrics['context_switches']
    })

@app.route('/api/add_task', methods=['POST'])
def add_task():
    try:
        data = request.json
        task = scheduler.add_task(
            priority=int(data.get('priority', 1)),
            cpu_burst=float(data.get('cpu_burst', 5.0)),
            memory_footprint=int(data.get('memory_footprint', 1024))
        )
        return jsonify({'status': 'success', 'task': task.to_dict()})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400

@app.route('/api/start_scheduler')
def start_scheduler():
    scheduler.start()
    return jsonify({'status': 'success', 'message': 'Scheduler started'})

@app.route('/api/stop_scheduler')
def stop_scheduler():
    scheduler.stop()
    return jsonify({'status': 'success', 'message': 'Scheduler stopped'})

if __name__ == '__main__':
    print("Server starting...")
    app.run()
