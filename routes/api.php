<?php

use Illuminate\Http\Request;
use Illuminate\Support\Facades\Route;
use App\Http\Controllers\ProductController;
use App\Http\Controllers\AuthController;
use App\Http\Controllers\CategoryController;
use App\Http\Controllers\OrderController;
use App\Http\Controllers\InventoryLogController;


Route::post('/login', [AuthController::class, 'login']);

//Ruoutes protected by sanctum 

Route::middleware('auth:sanctum')->group(function(){
    
    Route::post('register', [AuthController::class, 'register']);
    Route::get('/user', function (Request $request) {
        return $request->user();
        })->middleware('auth:sanctum');
    Route::delete('/logout', [AuthController::class, 'logout']);
        
        
    Route::get('/products/{id}', [ProductController::class, 'show']);      
    Route::get('/products', [ProductController::class, 'index']);
    Route::get('/categories/{id}', [CategoryController::class, 'show']);
    Route::get('/categories', [CategoryController::class, 'index']);

    Route::get('/orders', [OrderController::class, 'index']);
    Route::get('/orders/{id}', [OrderController::class, 'show']);
    Route::post('/orders', [OrderController::class, 'store']);
    Route::post('/orders/{id}/cancel', [OrderController::class, 'cancel']);

    Route::get('/inventory-logs', [InventoryLogController::class, 'index']);
    Route::post('/inventory-logs', [InventoryLogController::class, 'store']);
    Route::get('/inventory-logs/product/{product}', [InventoryLogController::class, 'byProduct']);
    Route::get('/inventory-logs/{id}', [InventoryLogController::class, 'show']);
    
    Route::middleware('role:admin')->group(function(){

        Route::post('/products', [ProductController::class, 'store']);
        Route::put('/products/{id}', [ProductController::class, 'update']);
        Route::delete('products/{id}', [ProductController::class, 'destroy']);

        Route::post('/categories', [CategoryController::class, 'store']);
        Route::put('/categories/{id}', [CategoryController::class, 'update']);
        Route::delete('/categories/{id}', [CategoryController::class, 'destroy']);
        
    });
});

