USE [QLBH_ThucHanh];
GO

IF OBJECT_ID(N'dbo.AppRoles', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.AppRoles (
        RoleId INT IDENTITY(1,1) NOT NULL
            CONSTRAINT PK_AppRoles PRIMARY KEY,
        RoleCode NVARCHAR(30) NOT NULL
            CONSTRAINT UQ_AppRoles_RoleCode UNIQUE
    );
END;
GO

IF OBJECT_ID(N'dbo.AppPermissions', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.AppPermissions (
        PermissionCode NVARCHAR(50) NOT NULL
            CONSTRAINT PK_AppPermissions PRIMARY KEY,
        Description NVARCHAR(200) NOT NULL
    );
END;
GO

IF OBJECT_ID(N'dbo.RolePermissions', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.RolePermissions (
        RoleId INT NOT NULL,
        PermissionCode NVARCHAR(50) NOT NULL,
        CONSTRAINT PK_RolePermissions PRIMARY KEY (RoleId, PermissionCode),
        CONSTRAINT FK_RolePermissions_AppRoles
            FOREIGN KEY (RoleId) REFERENCES dbo.AppRoles (RoleId),
        CONSTRAINT FK_RolePermissions_AppPermissions
            FOREIGN KEY (PermissionCode) REFERENCES dbo.AppPermissions (PermissionCode)
    );
END;
GO

IF OBJECT_ID(N'dbo.AppUsers', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.AppUsers (
        UserId INT IDENTITY(1,1) NOT NULL
            CONSTRAINT PK_AppUsers PRIMARY KEY,
        Username NVARCHAR(100) NOT NULL
            CONSTRAINT UQ_AppUsers_Username UNIQUE,
        PasswordSalt BINARY(16) NOT NULL,
        PasswordHash BINARY(32) NOT NULL,
        RoleId INT NOT NULL,
        IsActive BIT NOT NULL
            CONSTRAINT DF_AppUsers_IsActive DEFAULT (1),
        CreatedAt DATETIME2(0) NOT NULL
            CONSTRAINT DF_AppUsers_CreatedAt DEFAULT (SYSUTCDATETIME()),
        CONSTRAINT FK_AppUsers_AppRoles
            FOREIGN KEY (RoleId) REFERENCES dbo.AppRoles (RoleId)
    );
END;
GO

IF NOT EXISTS (SELECT 1 FROM dbo.AppRoles WHERE RoleCode = N'quanly')
    INSERT INTO dbo.AppRoles (RoleCode) VALUES (N'quanly');
IF NOT EXISTS (SELECT 1 FROM dbo.AppRoles WHERE RoleCode = N'nhanvien')
    INSERT INTO dbo.AppRoles (RoleCode) VALUES (N'nhanvien');
GO

IF NOT EXISTS (SELECT 1 FROM dbo.AppPermissions WHERE PermissionCode = N'data.read')
    INSERT INTO dbo.AppPermissions (PermissionCode, Description)
    VALUES (N'data.read', N'Xem dashboard và dữ liệu nghiệp vụ');
IF NOT EXISTS (SELECT 1 FROM dbo.AppPermissions WHERE PermissionCode = N'data.write')
    INSERT INTO dbo.AppPermissions (PermissionCode, Description)
    VALUES (N'data.write', N'Thêm, sửa và xóa dữ liệu nghiệp vụ');
IF NOT EXISTS (SELECT 1 FROM dbo.AppPermissions WHERE PermissionCode = N'orders.create')
    INSERT INTO dbo.AppPermissions (PermissionCode, Description)
    VALUES (N'orders.create', N'Tạo đơn hàng và cập nhật tồn kho');
GO

INSERT INTO dbo.RolePermissions (RoleId, PermissionCode)
SELECT r.RoleId, p.PermissionCode
FROM dbo.AppRoles AS r
CROSS JOIN dbo.AppPermissions AS p
WHERE r.RoleCode = N'quanly'
  AND p.PermissionCode IN (N'data.read', N'data.write', N'orders.create')
  AND NOT EXISTS (
      SELECT 1 FROM dbo.RolePermissions assigned
      WHERE assigned.RoleId = r.RoleId
        AND assigned.PermissionCode = p.PermissionCode
  );

INSERT INTO dbo.RolePermissions (RoleId, PermissionCode)
SELECT r.RoleId, p.PermissionCode
FROM dbo.AppRoles AS r
CROSS JOIN dbo.AppPermissions AS p
WHERE r.RoleCode = N'nhanvien'
  AND p.PermissionCode IN (N'data.read', N'orders.create')
  AND NOT EXISTS (
      SELECT 1 FROM dbo.RolePermissions assigned
      WHERE assigned.RoleId = r.RoleId
        AND assigned.PermissionCode = p.PermissionCode
  );
GO

UPDATE dbo.AppUsers
SET PasswordSalt = 0x20AABDB07D644D26FA404C114E957702,
    PasswordHash = 0xE166731E957BCDCDEF2E39998655F55C28BBF38C7F88E4E9560687FE00765328,
    RoleId = (SELECT RoleId FROM dbo.AppRoles WHERE RoleCode = N'quanly'),
    IsActive = 1
WHERE Username = N'quanly';

INSERT INTO dbo.AppUsers (Username, PasswordSalt, PasswordHash, RoleId)
SELECT N'quanly',
       0x20AABDB07D644D26FA404C114E957702,
       0xE166731E957BCDCDEF2E39998655F55C28BBF38C7F88E4E9560687FE00765328,
       r.RoleId
FROM dbo.AppRoles AS r
WHERE r.RoleCode = N'quanly'
  AND NOT EXISTS (SELECT 1 FROM dbo.AppUsers WHERE Username = N'quanly');

UPDATE dbo.AppUsers
SET PasswordSalt = 0x41F3D41941387F7DA840EEEA6702B69F,
    PasswordHash = 0x9C0C9CA7AB754B7D9F1082E9C9EED42C1C21593F7A836C3C3CEB3BD03D3A075D,
    RoleId = (SELECT RoleId FROM dbo.AppRoles WHERE RoleCode = N'nhanvien'),
    IsActive = 1
WHERE Username = N'nhanvien';

INSERT INTO dbo.AppUsers (Username, PasswordSalt, PasswordHash, RoleId)
SELECT N'nhanvien',
       0x41F3D41941387F7DA840EEEA6702B69F,
       0x9C0C9CA7AB754B7D9F1082E9C9EED42C1C21593F7A836C3C3CEB3BD03D3A075D,
       r.RoleId
FROM dbo.AppRoles AS r
WHERE r.RoleCode = N'nhanvien'
  AND NOT EXISTS (SELECT 1 FROM dbo.AppUsers WHERE Username = N'nhanvien');
GO
