const $ = id => document.getElementById(id);

function showToast(message){
  const toast = $('toast');
  toast.textContent = message;
  toast.classList.add('show');
  setTimeout(()=>toast.classList.remove('show'),2600);
}

function setActive(cardId, active){
  const card = $(cardId);
  if(!card) return;
  card.classList.toggle('active-device', !!active);
}

function updateClock(){
  const el = $('clockDash');
  if(el) el.textContent = new Date().toLocaleString('vi-VN');
}
setInterval(updateClock,1000);
updateClock();

async function api(url){
  try{
    const res = await fetch(url,{cache:'no-store'});
    return await res.json();
  }catch(err){
    console.warn('API offline:',url,err);
    return null;
  }
}

async function toggleLight(){
  const data = await api('/toggle_light');
  if(data) showToast(data.web_light_on || data.light_on ? 'Đã bật đèn web' : 'Đã tắt đèn web');
  loadStatus();
}

async function toggleFan(){
  const data = await api('/toggle_fan');
  if(data && data.success === false) showToast(data.message || 'Quạt đang ở chế độ tự động');
  else if(data) showToast(data.fan_on ? 'Đã bật quạt' : 'Đã tắt quạt');
  loadStatus();
}

async function closeDoor(){
  const data = await api('/close_door');
  if(data) showToast('Đã gửi lệnh đóng cửa');
  loadStatus();
}

function renderStatus(data){
  if(!data) return;
  const lightOn = !!(data.web_light_on ?? data.light_on);
  const pirLightOn = !!data.pir_light_on;
  const fanOn = !!data.fan_on;
  const doorOpen = !!data.door_open;
  const temp = Number(data.temperature || 0).toFixed(1);

  $('lightText').textContent = lightOn ? 'Đang bật' : 'Tắt';
  $('fanText').textContent = fanOn ? 'Đang bật' : 'Tắt';
  $('doorText').textContent = doorOpen ? 'Đang mở' : 'Đã đóng';
  $('tempText').textContent = temp;
  $('authText').textContent = data.authorized ? 'Chủ nhà' : 'Chưa xác thực';
  $('quickLight').textContent = lightOn ? 'Bật' : 'Tắt';
  if($('pirLightText')) $('pirLightText').textContent = pirLightOn ? 'Đang bật' : 'Tắt';
  if($('quickPirLight')) $('quickPirLight').textContent = pirLightOn ? 'Bật' : 'Tắt';
  $('quickFan').textContent = fanOn ? 'Bật' : 'Tắt';
  $('quickDoor').textContent = doorOpen ? 'Đang mở' : 'Đã đóng';
  $('quickTemp').textContent = `${temp} °C`;
  if($('lightSensorText')) $('lightSensorText').textContent = data.light_sensor ?? '--';
  if($('pirInText')) $('pirInText').textContent = Number(data.pir_inside || 0) ? 'Có người' : 'Không có';
  if($('pirOutText')) $('pirOutText').textContent = Number(data.pir_outside || 0) ? 'Có người' : 'Không có';
  if($('serialText')) $('serialText').textContent = data.serial_connected ? 'Đã kết nối' : 'Mất kết nối';
  $('fanNote').textContent = data.fan_control_allowed === false ? 'Tự động theo nhiệt độ' : 'Sẵn sàng điều khiển';

  setActive('lightCard', lightOn);
  setActive('pirLightCard', pirLightOn);
  setActive('fanCard', fanOn);
  setActive('doorCard', doorOpen);
}

async function loadStatus(){
  const data = await api('/status');
  renderStatus(data);
}

setInterval(loadStatus,1500);
loadStatus();
