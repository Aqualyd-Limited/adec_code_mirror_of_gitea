#!/home/adec/venvs/adec/bin/python
import queue
import subprocess
import sys
import threading
import tkinter as tk
from datetime import UTC
from datetime import datetime as dt
from functools import partial
from time import sleep
from tkinter import ttk

import adec_platform
import cfg
import utils
import winch
import SM16relind
import lib8relind
import lines
import linear

logger = utils.setupLogging(cfg.logDirectory, 'adec_move')


def handle_uncaught_exception(exc_type, exc_value, exc_traceback):
    logger.critical("Uncaught exception, application will terminate.",
                    exc_info=(exc_type, exc_value, exc_traceback))


sys.excepthook = handle_uncaught_exception


# TODO: move to cfg module
default_linear_speed = 1.5  # [mm/s]
default_rotary_speed = 4  # [RPM]

repeat_delay = 10  # [ms]
repeat_interval = 750  # [ms]

status_interval = 50  # [ms] how often to check the status queue for new messages

rotary_position_interval = 2  # [s] how often to send position status messages to the GUI
linear_position_interval = 1  # [s] how often to send position status messages to the GUI

rotary_timeout = 1000  # [ms]
linear_timeout = 1000  # [ms]


def window_closed(root, job, queues):
    """Call to nicely end the whole program."""
    if job:
        root.after_cancel(job)

    for q in queues:
        q.put({'action': 'turn off'})
    sleep(2)  # time for the threads to get the message and turn things off

    root.quit()


def on_exit(root, job, sig, queues):
    """Call when the Windows cmd console closes."""
    if job:
        root.after_cancel(job)

    root.quit()

    # not sure why this call is needed...
    if job:
        window_closed(root, job, queues)


class RepeatingButton(ttk.Button):
    """Make a ttk.Button repeating like tk.Button can."""

    def __init__(
        self,
        parent,
        text,
        command,
        command_on_release=None,
        key=None,
        repeat_delay=10,
        repeat_interval=500,
        **kwargs
        ):
        super().__init__(
            master=parent,
            text=text,
            command=command,
            # takefocus=False,
            **kwargs)
        self.command = command
        self.command_on_release = command_on_release
        self.repeat_delay = repeat_delay
        self.repeat_interval = repeat_interval
        self._timer_id = None
        self.is_pressed = False

        # Bind press and release events to control the repeat loop
        self.bind('<ButtonPress-1>', self._on_press)
        self.bind('<ButtonRelease-1>', self._on_release)
        self.bind('<Leave>', self._on_release)  # Stop if mouse leaves button area
        # if key:
        #     self.winfo_toplevel().bind(f'<KeyPress-{key}>', self._on_press)
        #     self.winfo_toplevel().bind(f'<KeyRelease-{key}>', self._on_release)

    def _on_press(self, event=None):
        if self.is_pressed:
            return 'break'
        self.is_pressed = True
        if 'disabled' not in self.state():
            # print('on_press')
            # print(event.serial)

            self._timer_id = self.after(self.repeat_delay, self._repeat_loop)

        return 'break'

    def _repeat_loop(self):
        if self.is_pressed:
            self.command()
            self._timer_id = self.after(self.repeat_interval, self._repeat_loop)

    def _on_release(self, event=None):
        if not self.is_pressed:
            return 'break'

        self.is_pressed = False

        if self._timer_id and 'disabled' not in self.state():
            self.after_cancel(self._timer_id)
            self._timer_id = None

        if 'disabled' not in self.state() and self.command_on_release is not None:
            # print('on_release')
            # print(event.serial)

            self.command_on_release()

        return 'break'

class GUI:
    def __init__(self,
        root,
        rotary_queue,
        linear_queue,
        sphere_queue,
        platform_queue,
        status_queue
        ):

        self.root = root
        self.job = None
        self.linear_queue = linear_queue
        self.rotary_queue = rotary_queue
        self.sphere_queue = sphere_queue
        self.status_queue = status_queue
        self.platform_queue = platform_queue

        root.title("ADEC move")
        #root.geometry("1600x800")
        # root.configure(background='gold1')

        std_font = 'Helvetica'
        std_size = 16
        style = ttk.Style()
        style.configure("TButton", font=(std_font, std_size))
        style.configure('TLabel', font=(std_font, std_size))
        style.configure('TEntry', font=(std_font, std_size))
        style.configure('TCheckbutton', font=(std_font, std_size))
        #style.map(
        #    'TButton',
        #    background=[('active', '!pressed', 'SystemButtonFace')],
        #    relief=[('pressed', tk.FLAT), ('!pressed', tk.FLAT)]
        #)

        ctl_frame = ttk.Frame(self.root)
        action_frame = ttk.Frame(self.root)
        btn_frame = ttk.Frame(self.root)

        ctl_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        action_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        btn_frame.pack(side=tk.TOP, fill=tk.X, expand=True)

        rot_frame = ttk.Frame(ctl_frame)
        rot_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        ttk.Separator(ctl_frame, orient='horizontal').pack(side=tk.TOP, fill=tk.X)

        linear_frame = ttk.Frame(ctl_frame)
        linear_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        ttk.Separator(ctl_frame, orient='horizontal').pack(side=tk.TOP, fill=tk.X)

        relay_frame = ttk.Frame(ctl_frame)
        relay_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        ttk.Separator(ctl_frame, orient='horizontal').pack(side=tk.TOP, fill=tk.X)

        test_frame = ttk.Frame(ctl_frame)
        test_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        ###########################################
        # Rotary actuators
        enable_frame = ttk.Frame(rot_frame)
        enable_frame.pack(side=tk.TOP, fill=tk.X, expand=tk.YES)

        self.rotary_state = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            enable_frame,
            text='Enable rotary actuator(s)',
            variable=self.rotary_state,
            command=self.toggle_rotary
        ).pack(side=tk.LEFT, expand=tk.NO, anchor=tk.W, padx=10, pady=10)

        self.rotary_ready = ttk.Label(enable_frame, text='')
        self.rotary_ready.pack(side=tk.LEFT, expand=tk.NO, anchor=tk.W, padx=10, pady=10)

        self.rot_buttons = []
        self.rot_values = []
        for keys, act, w_name in zip((('o', 'p'), (None, None)), [1, 2], ('Sphere', 'Weight')):
            container = ttk.Frame(rot_frame)
            container.pack(fill=tk.X, expand=tk.YES)

            label = ttk.Label(container, text=f'{w_name} winch (# {act})')
            label.pack(side=tk.LEFT, fill=tk.X, expand=tk.NO, padx=10, pady=10)

            up = RepeatingButton(
                container,
                text='Haul in',
                state='disabled',
                command=lambda n=act: self.move_rotary('haul in', n),
                command_on_release=lambda n=act: self.stop_rotary(n),
                key=keys[0],
                repeat_delay=repeat_delay,
                repeat_interval=repeat_interval)
            up.pack(side=tk.LEFT, expand=tk.NO, anchor=tk.W, padx=10, pady=10)

            down = RepeatingButton(
                container,
                text='Pay out',
                state='disabled',
                command=lambda n=act: self.move_rotary('pay out', n),
                command_on_release=lambda n=act: self.stop_rotary(n),
                key=keys[1],
                repeat_delay=repeat_delay,
                repeat_interval=repeat_interval)
            down.pack(side=tk.LEFT, expand=tk.NO, anchor=tk.W, padx=10, pady=10)

            self.rot_buttons.extend((up, down))

            # A label showing the line out
            self.rot_values.append(tk.StringVar(value='-- °'))
            ttk.Label(container, textvariable=self.rot_values[-1])\
                .pack(side=tk.LEFT, expand=tk.NO, anchor=tk.W, padx=10, pady=10)

        container = ttk.Frame(rot_frame)
        container.pack(side=tk.TOP, fill=tk.X, expand=tk.YES)
        ttk.Label(container, text='Speed:').pack(side=tk.LEFT, padx=10, pady=10)
        self.rot_speed = tk.DoubleVar(value=default_rotary_speed)
        ttk.Entry(
            container,
            textvariable=self.rot_speed,
            justify='right',
            width=10,
            style='TEntry',
            font=style.lookup('TEntry', 'font')
            ).pack(side=tk.LEFT, padx=5, fill=tk.X, expand=tk.NO)
        ttk.Label(container, text=' RPM').pack(side=tk.LEFT, padx=10, pady=10)

        ###########################################
        # linear actuators
        enable_frame = ttk.Frame(linear_frame)
        enable_frame.pack(side=tk.TOP, fill=tk.X, expand=tk.YES)

        self.linear_state = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            enable_frame,
            text='Enable linear actuators',
            variable=self.linear_state,
            command=self.toggle_linear
        ).pack(side=tk.LEFT, expand=tk.NO, anchor=tk.W, padx=10, pady=10)

        self.linear_ready = ttk.Label(enable_frame, text='')
        self.linear_ready.pack(side=tk.LEFT, expand=tk.NO, anchor=tk.W, padx=10, pady=10)

        self.linear_together = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            linear_frame,
            text='Move together',
            variable=self.linear_together
        ).pack(side=tk.TOP, pady=10, anchor=tk.W)

        self.linear_buttons = []
        self.linear_values = []
        # bind keys to each button
        keys = (('q', 'w'), ('a', 's'), ('z', 'x'))

        for k, act in zip(keys, [1, 2, 3]):
            container = ttk.Frame(linear_frame)
            container.pack(side=tk.TOP, fill=tk.X, expand=tk.YES)

            label = ttk.Label(container, text=f'Linear {act}')
            label.pack(side=tk.LEFT, fill=tk.X, expand=tk.NO, padx=10, pady=10)

            up = RepeatingButton(
                container,
                text='Raise',
                state='disabled',
                command=lambda n=act: self.move_linear('raise', n),
                command_on_release=lambda n=act: self.stop_linear(n),
                key=k[0],
                repeat_delay=repeat_delay,
                repeat_interval=repeat_interval)
            up.pack(side=tk.LEFT, expand=tk.NO, anchor=tk.W, padx=10, pady=10)

            down = RepeatingButton(
                container,
                text='Lower',
                state='disabled',
                command=lambda n=act: self.move_linear('lower', n),
                command_on_release=lambda n=act: self.stop_linear(n),
                key=k[1],
                repeat_delay=repeat_delay,
                repeat_interval=repeat_interval)
            down.pack(side=tk.LEFT, expand=tk.NO, anchor=tk.W, padx=10, pady=10)

            self.linear_buttons.extend((up, down))

            # A label showing the extension out
            self.linear_values.append(tk.StringVar(value='-- mm'))
            ttk.Label(container, textvariable=self.linear_values[-1])\
                .pack(side=tk.LEFT, expand=tk.NO, anchor=tk.W, padx=10, pady=10)

        container = ttk.Frame(linear_frame)
        container.pack(side=tk.TOP, fill=tk.X, expand=tk.YES)
        ttk.Label(container, text='Speed:').pack(side=tk.LEFT, padx=10, pady=10)
        self.linear_speed = tk.DoubleVar(value=default_linear_speed)
        ttk.Entry(
            container,
            textvariable=self.linear_speed,
            justify='right',
            width=10,
            style='TEntry',
            font=style.lookup('TEntry', 'font')
            ).pack(side=tk.LEFT, padx=5, fill=tk.X, expand=tk.NO)
        ttk.Label(container, text=' mm/s').pack(side=tk.LEFT, padx=10, pady=10)

        ttk.Separator(action_frame, orient='horizontal').pack(side=tk.TOP, fill=tk.X)

        ##########################################
        # Some testing functionality
        sphere_btn_frame = ttk.Frame(test_frame)
        sphere_btn_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=tk.YES)
        ttk.Button(
            sphere_btn_frame,
            text='Test sphere deploy',
            command=self.sphere_deploy,
        ).pack(side=tk.LEFT, padx=5, pady=5)

        ttk.Button(
            sphere_btn_frame,
            text='Test sphere retrieval',
            command=self.sphere_retrieve,
        ).pack(side=tk.LEFT, padx=5, pady=5)

        ttk.Button(
            sphere_btn_frame,
            text='Test platform rotation',
            command=self.platform_rotate,
        ).pack(side=tk.LEFT, padx=5, pady=5)

        ###########################################
        # Power relays for some other equipment
        misc_frame = ttk.Frame(relay_frame)
        misc_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=tk.YES)

        self.ct_power_state = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            misc_frame,
            text='CT sensor power',
            variable=self.ct_power_state,
            command=self.toggle_ct_power
        ).pack(side=tk.LEFT, expand=tk.NO, anchor=tk.W, padx=10, pady=10)

        self.modem_power_state = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            misc_frame,
            text='Modem power',
            variable=self.modem_power_state,
            command=self.toggle_modem_power
        ).pack(side=tk.LEFT, expand=tk.NO, anchor=tk.W, padx=10, pady=10)

        rotary_frame = ttk.Frame(relay_frame)
        rotary_frame.pack(side=tk.TOP, fill=tk.X, expand=tk.YES)

        self.rot1state = tk.BooleanVar(value=False)
        self.rot2state = tk.BooleanVar(value=False)

        ttk.Checkbutton(
            rotary_frame,
            text='Sphere (#1)',
            variable=self.rot1state,
            command=lambda: self.toggle_rotary_power(1, self.rot1state)
        ).pack(side=tk.LEFT, expand=tk.NO,  anchor=tk.W, padx=10, pady=10)

        ttk.Checkbutton(
            rotary_frame,
            text='Weight (#2)',
            variable=self.rot2state,
            command=lambda: self.toggle_rotary_power(2, self.rot2state)
        ).pack(side=tk.LEFT, expand=tk.NO,  anchor=tk.W, padx=10, pady=10)

        linear_relay_frame = ttk.Frame(relay_frame)
        linear_relay_frame.pack(side=tk.TOP, fill=tk.X, expand=tk.YES)

        self.linear1state = tk.BooleanVar(value=False)
        self.linear2state = tk.BooleanVar(value=False)
        self.linear3state = tk.BooleanVar(value=False)

        ttk.Checkbutton(
            linear_relay_frame,
            text='Linear 1',
            variable=self.linear1state,
            command=lambda: self.toggle_linear_power(1, self.linear1state)
        ).pack(side=tk.LEFT, expand=tk.NO,  anchor=tk.W, padx=10, pady=10)

        ttk.Checkbutton(
            linear_relay_frame,
            text='Linear 2',
            variable=self.linear2state,
            command=lambda: self.toggle_linear_power(2, self.linear2state)
        ).pack(side=tk.LEFT, expand=tk.NO,  anchor=tk.W, padx=10, pady=10)

        ttk.Checkbutton(
            linear_relay_frame,
            text='Linear 3',
            variable=self.linear3state,
            command=lambda: self.toggle_linear_power(3, self.linear3state)
        ).pack(side=tk.LEFT, expand=tk.NO,  anchor=tk.W, padx=10, pady=10)

        nortek_frame = ttk.Frame(relay_frame)
        nortek_frame.pack(side=tk.TOP, fill=tk.X, expand=tk.YES)

        state1 = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            nortek_frame,
            text=f'Nortek 1 power',
            variable=state1,
            command=lambda: self.toggle_nortek_power(1, state1)
        ).grid(row=0, column=0, padx=10, pady=10)

        state2 = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            nortek_frame,
            text=f'Nortek 2 power',
            variable=state2,
            command=lambda: self.toggle_nortek_power(2, state2)
        ).grid(row=0, column=1, padx=10, pady=10)

        state3 = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            nortek_frame,
            text=f'Nortek 3 power',
            variable=state3,
            command=lambda: self.toggle_nortek_power(3, state3)
        ).grid(row=1, column=0, padx=10, pady=10)

        state4 = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            nortek_frame,
            text=f'Nortek 4 power',
            variable=state4,
            command=lambda: self.toggle_nortek_power(4, state4)
        ).grid(row=1, column=1, padx=10, pady=10)

        # Action buttons
        deploy_go_btn = ttk.Button(
            action_frame,
            text='Start deployment',
            command=self.deploy_go
        ).pack(side=tk.LEFT, padx=5, pady=5)
        deploy_stop_btn = ttk.Button(
            action_frame,
            text='Stop deployment',
            command=self.deploy_stop
        ).pack(side=tk.RIGHT, padx=5, pady=5)


        # Window buttons
        ttk.Separator(btn_frame, orient='horizontal').pack(side=tk.TOP, fill=tk.X)
        close_btn = ttk.Button(btn_frame, text='Close', command=self.close)
        close_btn.pack(side=tk.RIGHT, padx=5, pady=5)

        self.update_status()

    def deploy_go(self):
        print('Restarting deployment service')
        subprocess.call(['sudo', 'systemctl', 'restart', 'adec_controller'])

    def deploy_stop(self):
        print('Stopping deployment service')
        subprocess.call(['sudo', 'systemctl', 'stop', 'adec_controller'])

    def sphere_deploy(self):
        self.sphere_queue.put({'action': 'deploy'})

    def sphere_retrieve(self):
        self.sphere_queue.put({'action': 'retrieve'})

    def platform_rotate(self):
        self.platform_queue.put({'action': 'beam_map'})

    def update_status(self):
        """Updates the actuator position display."""

        while not self.status_queue.empty():
            msg = self.status_queue.get(block=False)
            # print(f'Received msg on status queue: {msg}')

            if msg.get('actuator_data') == 'linear':
                for i in range(3):
                    self.linear_values[i].set(f'{msg[i]*1000:.0f} mm')
            elif msg.get('actuator_data') == 'rotary':
                if msg['winch'] == 1:
                    self.rot_values[0].set(f'{msg["angle"]:.1f} °')
                if msg['winch'] == 2:
                    self.rot_values[1].set(f'{msg["angle"]:.1f} °')
            elif msg.get('actuator_status') == 'linear':
                if msg['status'] == 'off':
                    self.linear_ready.config(text = '')
                elif msg['status'] == 'starting':
                    self.linear_ready.config(text = '(not ready)')
                elif msg['status'] == 'started':
                    self.linear_ready.config(text = '(ready)')
            elif msg.get('actuator_status') == 'rotary':
                if msg['status'] == 'off':
                    self.rotary_ready.config(text = '')
                elif msg['status'] == 'starting':
                    self.rotary_ready.config(text = '(not ready)')
                elif msg['status'] == 'started':
                    self.rotary_ready.config(text = '(ready)')

        self.job = self.root.after(status_interval, self.update_status)

    def move_linear(self, direction, act_no):
        """Move the linear actuators as per the GUI."""
        def _move(speed, dir, act):
            self.linear_queue.put({
                'action': 'move',
                'speed': speed,
                'dir': dir,
                'actuator': act
            })

        if self.linear_together.get():
            for act in range(3):
                _move(self.linear_speed.get(), direction, act+1)
        else:
            _move(self.linear_speed.get(), direction, act_no)

    def stop_linear(self, act_no):
        """Stop the linear actuator."""
        def _stop(act):
            self.linear_queue.put({'action': 'stop', 'actuator': act})

        if self.linear_together.get():
            for act in range(3):
                _stop(act+1)
        else:
            _stop(act_no)

    def move_rotary(self, direction, act_no):
        """Move the rotary actuators as per the GUI."""
        self.rotary_queue.put({
            'action': 'move',
            'speed': self.rot_speed.get(),
            'actuator': act_no,
            'dir': direction
            })

    def stop_rotary(self, act_no):
        """Stop the rotary actuators as per the GUI."""
        self.rotary_queue.put({
            'action': 'stop',
            'actuator': act_no
            })

    def close(self):
        window_closed(
            self.root,
            None,
            [
                self.rotary_queue,
                self.linear_queue,
                self.sphere_queue,
                self.platform_queue
                ]
            )

    def toggle_linear(self):
        """Turn on or off the linear actuators."""
        state = self.linear_state.get()

        # sends command to the linear thread
        if state:
            self.linear_queue.put({'action': 'turn on'})
        else:
            self.linear_queue.put({'action': 'turn off'})

        # and sort the buttons too
        for b in self.linear_buttons:
            if state:
                b.configure(state=tk.NORMAL)
            else:
                b.configure(state=tk.DISABLED)

    def toggle_rotary(self):
        """Turn on or off the rotary actuators."""
        state = self.rotary_state.get()

        # sends command to the rotary thread
        if state:
            self.rotary_queue.put({'action': 'turn on'})
        else:
            self.rotary_queue.put({'action': 'turn off'})

        # and sort the buttons too
        for b in self.rot_buttons:
            if state:
                b.configure(state=tk.NORMAL)
            else:
                b.configure(state=tk.DISABLED)

    def toggle_ct_power(self):
        """Turn on or off the CT sensor."""
        state = self.ct_power_state.get()

        rel = SM16relind.SM16relind(cfg.ct_stack)
        if state:
            print('Turning on CT sensor power')
            rel.set(cfg.ct_relay, 1)
        else:
            print('Turning off CT sensor power')
            rel.set(cfg.ct_relay, 0)


    def toggle_modem_power(self):
        """Turn on or off the modem."""
        state = self.modem_power_state.get()

        if state:
            print('Turning on modem power')
            utils.modem_power(1)
        else:
            print('Turning off modem power')
            utils.modem_power(0)


    def toggle_nortek_power(self, nortek_relay, st):
        """Turn on or off a nortek."""

        if st.get():
            print(f'Turning on nortek {nortek_relay} power')
            lib8relind.set(cfg.nortek_stack, nortek_relay, 1)
        else:
            print(f'Turning off nortek {nortek_relay} power')
            lib8relind.set(cfg.nortek_stack, nortek_relay, 0)

    def toggle_rotary_power(self, rot_id, state):
        """Turn on or off a rotary winch."""

        if state.get():
            print(f'Turning on rotary {rot_id}')
            lib8relind.set(
                stack=cfg.r_stack[rot_id],
                relay=cfg.r_relay[rot_id],
                value=1
            )
        else:
            print(f'Turning off rotary {rot_id}')
            lib8relind.set(
                stack=cfg.r_stack[rot_id],
                relay=cfg.r_relay[rot_id],
                value=0
            )

    def toggle_linear_power(self, linear_id, state):
        """Turn on or off a linear actuator."""

        if state.get():
            print(f'Turning on linear {linear_id}')
            linear.power_on([linear_id,])
        else:
            print(f'Turning off linear {linear_id}')
            linear.power_off([linear_id,])

def linear_control(q_cmd, q_status):
    """Control the linear actuators.

    Expects to run in it's own thread and communicates with the actuators.
    """

    # How often to send position information to the GUI

    testing = False
    debug = True
    enabled = False
    jog_setup = False
    state = 'off'

    p = adec_platform.Platform()

    last_position_time = dt.now(UTC)

    while True:
        while not q_cmd.empty():
            msg = q_cmd.get()
            if debug: print(msg)
            if testing: continue

            if msg['action'] == 'turn on':
                if debug: print('Turning on linear actuators')
                q_status.put({'actuator_status': 'linear', 'status': 'starting'})
                p._startup()
                state = 'on'
                p.enable_all()
                q_status.put({'actuator_status': 'linear', 'status': 'started'})
                enabled = True

            if msg['action'] == 'stop':
                if state == 'on':
                    act_id = str(msg['actuator'])
                    if debug: print(f'Stopping linear actuator {act_id}')
                    p.stop(str(act_id))
                    jog_setup = False

            if msg['action'] == 'turn off':
                if state != 'off':
                    if debug: print('Turning off linear actuators')
                    p.disable_all()
                    p._shutdown()
                    q_status.put({'actuator_status': 'linear', 'status': 'off'})
                enabled = False
                state = 'off'

            if msg['action'] == 'move':
                act_id = str(msg['actuator'])
                if not jog_setup:
                    p.jog_setup(act_id, linear_timeout)
                    jog_setup = True

                # status = p.get_status(act_id)
                # print(status)

                if state == 'on':
                    s = msg['speed']
                    if msg["dir"] == 'raise':
                        s = s * -1
                    p.jog(s, act_id, linear_timeout)

        sleep(0.05)

        # periodically get the actuator positions and send back to GUI
        if (dt.now(UTC) - last_position_time).total_seconds() >= linear_position_interval:
            pos = p.at()
            q_status.put({'actuator_data': 'linear', 0: pos[0], 1: pos[1], 2: pos[2]})
            last_position_time = dt.now(UTC)


def rotary_control(q_cmd, q_status):
    """Control the rotary actuators.

    Expects to run in it's own thread and communicates with the actuators.
    """

    db = utils.database(cfg.db_file)

    winch2 = True

    w1 = winch.Winch(db, winch=1)
    if winch2:
        w2 = winch.Winch(db, winch=2)

    testing = False
    debug = True
    enabled = False
    state = 'off'
    last_position_time = dt.now(UTC)

    while True:
        while not q_cmd.empty():
            msg = q_cmd.get()
            if debug: print(msg)
            if testing:
                continue

            if msg['action'] == 'turn on':
                if debug: print('Turning on rotary')
                state = 'on'
                q_status.put({'actuator_status': 'rotary', 'status': 'starting'})
                w1._startup()
                if winch2: w2._startup()
                w1.rot.enable()
                if winch2: w2.rot.enable()
                w1.rot.set_motion_profile(max_accel=10)
                if winch2: w2.rot.set_motion_profile(max_accel=10)
                q_status.put({'actuator_status': 'rotary', 'status': 'started'})
                enabled = True

            if msg['action'] == 'stop':
                if state == 'on':
                    if debug: print('Stopping rotary')
                    if msg['actuator'] == 1:
                        w1.move(0)
                    if msg['actuator'] == 2:
                        w2.move(0)

            if msg['action'] == 'turn off':
                if state != 'off':
                    if debug: print('Turning off rotary')
                    w1.rot.disable()
                    if winch2: w2.rot.disable()
                    w1._shutdown()
                    if winch2: w2._shutdown()
                    q_status.put({'actuator_status': 'rotary', 'status': 'off'})
                state = 'off'
                enabled = False

            if msg['action'] == 'move':
                if state == 'on':
                    s = msg['speed']
                    if msg["dir"] == 'pay out':
                        s = s * -1
                    if msg['actuator'] == 1:
                        w1.move(s)
                        w1.rot._enable_timeout(rotary_timeout)
                    if msg['actuator'] == 2:
                        w2.move(s)
                        w2.rot._enable_timeout(rotary_timeout)

        sleep(0.05)

        # periodically get the actuator positions and send back to GUI
        if (dt.now(UTC) - last_position_time).total_seconds() >= rotary_position_interval:
            if enabled:
                angle1 = w1.rot.system_info().total_degrees
                q_status.put({'actuator_data': 'rotary', 'winch': 1, 'angle': angle1})
                if winch2:
                    angle2 = w2.rot.system_info().total_degrees
                q_status.put({'actuator_data': 'rotary', 'winch': 2, 'angle': angle2})
                last_position_time = dt.now(UTC)


def sphere_control(q_cmd, q_status):
    """Retrieves and deploys the sphere."""

    debug = True
    testing = False

    db = utils.database(cfg.db_file)
    ctl = lines.Lines(db, use_steps=True)

    while True:
        while not q_cmd.empty():
            msg = q_cmd.get()
            if debug:
                print(msg)
            if testing:
                sleep(0.1)
                continue

            if msg['action'] == 'retrieve':
                ctl.stow()

            if msg['action'] == 'deploy':
                ctl.deploy()

            if msg['action'] == 'turn off':
                ctl.shutdown()
                ctl.power_down()

        sleep(0.1)


def platform_control(q_cmd, q_status):
    """Does a tranducer platform rotation."""

    debug = True
    testing = False

    p = adec_platform.Platform()

    while True:
        while not q_cmd.empty():
            msg = q_cmd.get()
            if debug:
                print(msg)
            if testing:
                sleep(0.1)
                continue

            if msg['action'] == 'beam_map':
                p.beam_map(10, 10)

        sleep(0.1)


######################################################################################
def main():
    """A simple GUI to control ADEC rotary and linear actuators."""

    # Rotary and linear queues flow from GUI to individual threads
    # Status queue flows from individual threads to GUI
    q_rotary = queue.Queue()
    q_linear = queue.Queue()
    q_status = queue.Queue()
    q_sphere = queue.Queue()
    q_platform = queue.Queue()

    t_rotary = threading.Thread(target=rotary_control, args=(q_rotary, q_status))
    t_linear = threading.Thread(target=linear_control, args=(q_linear, q_status))
    t_sphere = threading.Thread(target=sphere_control, args=(q_sphere, q_status))
    t_platform = threading.Thread(target=platform_control, args=(q_platform, q_status))

    # so the threads close when main() ends
    t_rotary.daemon = True
    t_linear.daemon = True
    t_sphere.daemon = True
    t_platform.daemon = True

    root = tk.Tk()
    gui = GUI(root, q_rotary, q_linear, q_sphere, q_platform, q_status)

    t_rotary.start()
    t_linear.start()
    t_sphere.start()
    t_platform.start()

    # For Windows, catch when the console is closed
    if sys.platform == "win32":
        import win32api
        win32api.SetConsoleCtrlHandler(
            partial(on_exit, gui.root, gui.job, [q_rotary, q_linear, q_sphere, q_platform]),
            True
            )

    # Start the Tkinter event loop
    root.protocol(
        "WM_DELETE_WINDOW",
        lambda: window_closed(root, gui.job, [q_rotary, q_linear, q_sphere, q_platform]))
    root.mainloop()


if __name__ == "__main__":
    main()
