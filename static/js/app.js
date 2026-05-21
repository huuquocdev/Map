document.addEventListener("DOMContentLoaded", () => {
  const sidebar = document.getElementById("appSidebar");
  const sidebarToggle = document.getElementById("sidebarToggle");
  const sidebarBackdrop = document.getElementById("sidebarBackdrop");
  const isMobile = () => window.matchMedia("(max-width: 760px)").matches;

  if (sidebar && sidebarToggle) {
    sidebarToggle.addEventListener("click", () => {
      if (isMobile()) {
        sidebar.classList.toggle("open");
        document.body.classList.toggle("sidebar-open", sidebar.classList.contains("open"));
      } else {
        sidebar.classList.toggle("collapsed");
      }
    });
  }

  if (sidebar && sidebarBackdrop) {
    sidebarBackdrop.addEventListener("click", () => {
      sidebar.classList.remove("open");
      document.body.classList.remove("sidebar-open");
    });
  }

  if (sidebar) {
    sidebar.querySelectorAll("a").forEach((link) => {
      link.addEventListener("click", () => {
        if (isMobile()) {
          sidebar.classList.remove("open");
          document.body.classList.remove("sidebar-open");
        }
      });
    });
  }

  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      const message = form.getAttribute("data-confirm") || "Xác nhận thao tác?";
      if (!window.confirm(message)) {
        event.preventDefault();
      }
    });
  });

  document.querySelectorAll("[data-toggle-password]").forEach((button) => {
    button.addEventListener("click", () => {
      const selector = button.getAttribute("data-toggle-password");
      const input = document.querySelector(selector);
      const icon = button.querySelector("i");
      if (!input) {
        return;
      }
      const showing = input.type === "text";
      input.type = showing ? "password" : "text";
      if (icon) {
        icon.className = showing ? "bi bi-eye" : "bi bi-eye-slash";
      }
    });
  });

  const startPoint = document.getElementById("startPoint");
  const routeLine = document.getElementById("routeLine");
  const startMarker = document.getElementById("startMarker");
  const routeCopy = document.getElementById("routeCopy");
  const gpsLocateButton = document.getElementById("gpsLocateButton");
  const gpsStatus = document.getElementById("gpsStatus");
  const googleDirectionsLink = document.getElementById("googleDirectionsLink");

  function updateRoute() {
    if (!startPoint || !routeLine || !startMarker) {
      return;
    }
    const option = startPoint.selectedOptions[0];
    const sx = Number(option.dataset.x || 10);
    const sy = Number(option.dataset.y || 72);
    const tx = Number(startPoint.dataset.targetX || 50);
    const ty = Number(startPoint.dataset.targetY || 50);
    const targetName = startPoint.dataset.targetName || "điểm đến";
    routeLine.setAttribute("points", `${sx},${sy} ${tx},${ty}`);
    startMarker.style.left = `${sx}%`;
    startMarker.style.top = `${sy}%`;
    if (routeCopy) {
      routeCopy.textContent = `Từ ${option.textContent} đến ${targetName}. Đường gợi ý được vẽ thẳng từ điểm xuất phát đến marker đích trên bản đồ.`;
    }
    updateGoogleDirections();
  }

  if (startPoint) {
    startPoint.addEventListener("change", updateRoute);
    updateRoute();
  }

  const adminMapPicker = document.getElementById("adminMapPicker");
  const adminMapMarker = document.getElementById("adminMapMarker");

  function clamp(value, min, max) {
    return Math.min(Math.max(value, min), max);
  }

  function getCampusBounds() {
    if (!startPoint) {
      return null;
    }
    return {
      north: Number(startPoint.dataset.north),
      south: Number(startPoint.dataset.south),
      west: Number(startPoint.dataset.west),
      east: Number(startPoint.dataset.east),
    };
  }

  function percentToLatLng(x, y) {
    const bounds = getCampusBounds();
    if (!bounds) {
      return { lat: null, lng: null };
    }
    const px = clamp(Number(x), 0, 100);
    const py = clamp(Number(y), 0, 100);
    return {
      lat: bounds.north - (py / 100) * (bounds.north - bounds.south),
      lng: bounds.west + (px / 100) * (bounds.east - bounds.west),
    };
  }

  function latLngToPercent(lat, lng) {
    const bounds = getCampusBounds();
    if (!bounds) {
      return { x: 50, y: 50, inside: false };
    }
    const rawX = ((lng - bounds.west) / (bounds.east - bounds.west)) * 100;
    const rawY = ((bounds.north - lat) / (bounds.north - bounds.south)) * 100;
    return {
      x: clamp(rawX, 0, 100),
      y: clamp(rawY, 0, 100),
      inside: rawX >= 0 && rawX <= 100 && rawY >= 0 && rawY <= 100,
    };
  }

  function updateGoogleDirections(originLat, originLng) {
    if (!googleDirectionsLink || !startPoint) {
      return;
    }
    const targetLatRaw = (startPoint.dataset.targetLat || "").trim();
    const targetLngRaw = (startPoint.dataset.targetLng || "").trim();
    const targetLat = Number(targetLatRaw);
    const targetLng = Number(targetLngRaw);
    const hasUnitGps =
      targetLatRaw !== "" &&
      targetLngRaw !== "" &&
      Number.isFinite(targetLat) &&
      Number.isFinite(targetLng) &&
      !(targetLat === 0 && targetLng === 0);
    const destination = hasUnitGps
      ? `${targetLat},${targetLng}`
      : encodeURIComponent(
          startPoint.dataset.targetAddress || "Trường Đại học Khoa học Xã hội và Nhân văn, 10-12 Đinh Tiên Hoàng, Quận 1, Thành phố Hồ Chí Minh"
        );
    let origin = encodeURIComponent("My Location");
    if (Number.isFinite(originLat) && Number.isFinite(originLng)) {
      origin = `${originLat},${originLng}`;
    }
    const href = `https://www.google.com/maps/dir/?api=1&origin=${origin}&destination=${destination}&travelmode=walking`;
    googleDirectionsLink.href = href;
  }

  if (gpsLocateButton && startPoint && routeLine && startMarker) {
    gpsLocateButton.addEventListener("click", () => {
      if (!navigator.geolocation) {
        if (gpsStatus) {
          gpsStatus.textContent = "Trình duyệt không hỗ trợ định vị GPS.";
        }
        return;
      }
      gpsLocateButton.disabled = true;
      if (gpsStatus) {
        gpsStatus.textContent = "Đang lấy vị trí hiện tại của bạn...";
      }

      navigator.geolocation.getCurrentPosition(
        (position) => {
          const lat = position.coords.latitude;
          const lng = position.coords.longitude;
          const accuracy = Math.round(position.coords.accuracy || 0);
          const targetName = startPoint.dataset.targetName || "điểm đến";
          const point = latLngToPercent(lat, lng);
          const tx = Number(startPoint.dataset.targetX || 50);
          const ty = Number(startPoint.dataset.targetY || 50);

          startMarker.style.left = `${point.x}%`;
          startMarker.style.top = `${point.y}%`;
          routeLine.setAttribute("points", `${point.x},${point.y} ${tx},${ty}`);
          updateGoogleDirections(lat, lng);

          if (routeCopy) {
            routeCopy.textContent = `Từ vị trí GPS hiện tại của bạn đến ${targetName}.`;
          }
          if (gpsStatus) {
            const hasUnitGps = startPoint.dataset.targetLat && startPoint.dataset.targetLng;
            const scopeText = point.inside
              ? `Đã đưa marker xanh về vị trí GPS hiện tại của bạn trên bản đồ nội bộ. Độ chính xác GPS khoảng ${accuracy}m.`
              : `GPS hiện tại nằm ngoài khung hiệu chỉnh bản đồ nội bộ hoặc tín hiệu chưa ổn định. Tọa độ nhận được: ${lat.toFixed(7)}, ${lng.toFixed(7)}, độ chính xác khoảng ${accuracy}m. Marker xanh đã được kẹp vào mép gần nhất.`;
            gpsStatus.textContent = hasUnitGps
              ? `${scopeText} Link Google Maps cũng đã dùng GPS của bạn và tọa độ điểm đến đã lưu.`
              : `${scopeText} Điểm đến chưa có tọa độ riêng nên Google Maps tạm dẫn đến cơ sở 1; admin cần nhập latitude/longitude cho điểm này.`;
          }
          gpsLocateButton.disabled = false;
        },
        (error) => {
          if (gpsStatus) {
            const messages = {
              1: "Trình duyệt đang chặn quyền vị trí. Hãy cho phép Location/GPS cho trang 127.0.0.1 hoặc mở link Google Maps để Google hỏi quyền vị trí.",
              2: "Thiết bị/trình duyệt không cung cấp được vị trí hiện tại. Hãy bật GPS/Wi-Fi hoặc thử mở bằng trình duyệt ngoài.",
              3: "Lấy vị trí quá lâu và đã hết thời gian chờ. Hãy thử lại hoặc mở Google Maps trực tiếp.",
            };
            gpsStatus.textContent = messages[error.code] || `Không lấy được vị trí hiện tại: ${error.message}`;
          }
          updateGoogleDirections();
          gpsLocateButton.disabled = false;
        },
        {
          enableHighAccuracy: true,
          timeout: 10000,
          maximumAge: 30000,
        }
      );
    });

    if (navigator.permissions && navigator.permissions.query) {
      navigator.permissions.query({ name: "geolocation" }).then((permission) => {
        if (gpsStatus && permission.state === "denied") {
          gpsStatus.textContent = "Quyền vị trí đang bị chặn trong trình duyệt. Bấm biểu tượng quyền trên thanh địa chỉ để cho phép, hoặc mở Google Maps để dùng vị trí hiện tại.";
        }
      }).catch(() => {});
    }
  }

  function updateAdminMarker(x, y, syncInputs = true) {
    if (!adminMapMarker || !adminMapPicker) {
      return;
    }
    const px = clamp(Math.round(Number(x)), 0, 100);
    const py = clamp(Math.round(Number(y)), 0, 100);
    adminMapMarker.style.left = `${px}%`;
    adminMapMarker.style.top = `${py}%`;

    if (syncInputs) {
      const xInput = document.getElementById(adminMapPicker.dataset.xInput);
      const yInput = document.getElementById(adminMapPicker.dataset.yInput);
      if (xInput) {
        xInput.value = px;
      }
      if (yInput) {
        yInput.value = py;
      }
    }
  }

  function pickerCoordsFromEvent(event) {
    const rect = adminMapPicker.getBoundingClientRect();
    const x = ((event.clientX - rect.left) / rect.width) * 100;
    const y = ((event.clientY - rect.top) / rect.height) * 100;
    return { x, y };
  }

  if (adminMapPicker && adminMapMarker) {
    let dragging = false;

    adminMapPicker.addEventListener("click", (event) => {
      if (dragging) {
        return;
      }
      const point = pickerCoordsFromEvent(event);
      updateAdminMarker(point.x, point.y);
    });

    adminMapMarker.addEventListener("pointerdown", (event) => {
      dragging = true;
      adminMapMarker.setPointerCapture(event.pointerId);
      event.preventDefault();
    });

    adminMapMarker.addEventListener("pointermove", (event) => {
      if (!dragging) {
        return;
      }
      const point = pickerCoordsFromEvent(event);
      updateAdminMarker(point.x, point.y);
    });

    adminMapMarker.addEventListener("pointerup", (event) => {
      dragging = false;
      adminMapMarker.releasePointerCapture(event.pointerId);
      setTimeout(() => {
        dragging = false;
      }, 0);
    });

    ["map_x", "map_y"].forEach((id) => {
      const input = document.getElementById(id);
      if (!input) {
        return;
      }
      input.addEventListener("input", () => {
        const xInput = document.getElementById("map_x");
        const yInput = document.getElementById("map_y");
        updateAdminMarker(xInput.value, yInput.value, false);
      });
    });
  }
});
