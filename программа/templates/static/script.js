let currentFlight = {};
let selectedSeat = "";

function showScreen(screenId) {
    document.querySelectorAll('.screen').forEach(s => s.classList.remove('active'));
    document.getElementById('screen-' + screenId).classList.add('active');
}

function openFlightDetails(id, direction, date, time, model, price) {
    currentFlight = { id, direction, date, time, model, price };
    
    document.getElementById('det-route').innerText = direction;
    document.getElementById('det-date').innerText = `Вылет: ${date} в ${time}`;
    document.getElementById('det-model').innerText = `Самолет: ${model}`;
    document.getElementById('det-price').innerText = `Стоимость: ${price} ₽`;
    document.getElementById('book-flight-id').value = id;
    
    document.getElementById('btn-to-passenger').disabled = true;
    selectedSeat = "";

    fetch(`/api/seats/${id}`)
        .then(res => res.json())
        .then(data => {
            renderSeatMap(data.seats);
        });
        
    showScreen('details');
}

function renderSeatMap(seats) {
    const grid = document.getElementById('seat-grid');
    grid.innerHTML = '';

    if (seats.length === 0) {
        grid.innerHTML = '<p style="grid-column: 1/-1; text-align:center;">Места не найдены</p>';
        return;
    }

    const maxRow = Math.max(...seats.map(s => s.row_number));
    const letters = [...new Set(seats.map(s => s.seat_letter))].sort();

    grid.appendChild(createCell('')); 
    letters.forEach(letter => {
        const el = document.createElement('div');
        el.className = 'seat-label';
        el.innerText = letter;
        grid.appendChild(el);
    });
    grid.appendChild(createCell('')); 

    for (let r = 1; r <= maxRow; r++) {
        const rowLabel = document.createElement('div');
        rowLabel.className = 'seat-label';
        rowLabel.innerText = r;
        grid.appendChild(rowLabel);

        letters.forEach(letter => {
            const seatData = seats.find(s => s.row_number === r && s.seat_letter === letter);
            
            const el = document.createElement('div');
            if (seatData) {
                el.className = 'seat';
                if (seatData.occupied) {
                    el.classList.add('occupied');
                } else {
                    el.innerText = seatData.seat_number;
                    el.onclick = () => {
                        document.querySelectorAll('.seat').forEach(s => s.classList.remove('selected'));
                        el.classList.add('selected');
                        selectedSeat = seatData.seat_number;
                        document.getElementById('book-seat').value = selectedSeat;
                        document.getElementById('btn-to-passenger').disabled = false;
                    };
                }
            } else {
                el.style.visibility = 'hidden';
            }
            grid.appendChild(el);
        });

        const rowLabelRight = document.createElement('div');
        rowLabelRight.className = 'seat-label';
        rowLabelRight.innerText = r;
        grid.appendChild(rowLabelRight);
    }
}

function createCell(text) {
    const div = document.createElement('div');
    div.innerText = text;
    return div;
}

function goToPassenger() {
    if (!selectedSeat) return;
    showScreen('passenger');
}

function submitBooking() {
    const form = document.getElementById('passenger-form');
    if(!form.checkValidity()) { form.reportValidity(); return; }

    document.getElementById('conf-route').innerText = currentFlight.direction;
    document.getElementById('conf-seat').innerText = selectedSeat;
    document.getElementById('conf-name').innerText = document.getElementById('inp-fullname').value;
    document.getElementById('conf-price').innerText = `${currentFlight.price} ₽`;

    showScreen('confirm');
}

function finalConfirm() {
    const formData = new FormData();
    formData.append('flight_id', document.getElementById('book-flight-id').value);
    formData.append('full_name', document.getElementById('inp-fullname').value);
    formData.append('birth_date', document.getElementById('inp-birthdate').value);
    formData.append('pass_series', document.getElementById('inp-series').value);
    formData.append('pass_number', document.getElementById('inp-number').value);
    formData.append('email', document.getElementById('inp-email').value);
    formData.append('seat', selectedSeat);

    fetch('/api/book', {
        method: 'POST',
        body: formData
    })
    .then(res => res.json())
    .then(data => {
        if(data.status === 'success') {
            document.getElementById('final-ticket-id').innerText = data.ticket_id;
            showScreen('success');
        } else {
            alert('Ошибка: ' + data.message);
        }
    });
}